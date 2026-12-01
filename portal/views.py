from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    ApplicantRegistrationForm,
    ApprovalApplicationForm,
    ApprovalClarificationResponseForm,
    ComplianceSubmissionForm,
    EnterpriseForm,
    ForgotPasswordResetForm,
    OfficerApprovalDecisionForm,
    OfficerSchemeDecisionForm,
    OfficerTicketResponseForm,
    SchemeApplicationForm,
    SupportTicketForm,
)
from .models import (
    ApplicationAuditLog,
    ApprovalApplication,
    ApprovalCategory,
    ComplianceItem,
    ComplianceRecord,
    Enterprise,
    SchemeApplication,
    SupportScheme,
    SupportTicket,
)
from .sql_queries import (
    get_compliance_summary_by_sector,
    get_department_performance,
    get_portal_kpis,
    get_scheme_disbursement_summary,
    get_user_dashboard_metrics,
    search_support_schemes_sql,
)


def is_officer(user):
    return user.is_authenticated and user.is_staff


def _seed_compliance_for_enterprise(enterprise):
    """Automatically generate statutory compliance schedule when an enterprise registers."""
    today = timezone.localdate()
    offset_map = {
        'Monthly': 30,
        'Quarterly': 45,
        'Annual': 90,
        'One-Time': 60,
    }
    for item in ComplianceItem.objects.all():
        sectors = [s.strip() for s in item.applicable_sectors.split(',') if s.strip()]
        if 'All' in sectors or enterprise.sector in sectors:
            due = today + timedelta(days=offset_map.get(item.frequency, 45))
            ComplianceRecord.objects.get_or_create(
                enterprise=enterprise,
                compliance_item=item,
                defaults={'due_date': due, 'status': 'pending'},
            )


def home(request):
    kpis = get_portal_kpis()
    dept_metrics = get_department_performance()
    categories = ApprovalCategory.objects.all()[:6]
    schemes = SupportScheme.objects.filter(is_active=True)[:4]
    return render(
        request,
        'portal/home.html',
        {
            'kpis': kpis,
            'dept_metrics': dept_metrics,
            'categories': categories,
            'schemes': schemes,
        },
    )


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = ApplicantRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Account created! Register your enterprise to start single-window clearances.')
            return redirect('dashboard')
    else:
        form = ApplicantRegistrationForm()
    return render(request, 'portal/register.html', {'form': form})


def forgot_password(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = ForgotPasswordResetForm(request.POST)
        if form.is_valid():
            user = form.cleaned_data['user']
            user.set_password(form.cleaned_data['new_password'])
            user.save()
            messages.success(
                request,
                f'Password updated for "{user.username}". You can now sign in with your new password.',
            )
            return redirect('login')
    else:
        form = ForgotPasswordResetForm()
    return render(request, 'portal/forgot_password.html', {'form': form})


@login_required
def dashboard(request):
    if request.user.is_staff:
        return redirect('officer_dashboard')

    metrics = get_user_dashboard_metrics(request.user.id)
    enterprises = Enterprise.objects.filter(owner=request.user)
    recent_apps = (
        ApprovalApplication.objects.filter(enterprise__owner=request.user)
        .select_related('enterprise', 'category')[:5]
    )
    upcoming_compliances = (
        ComplianceRecord.objects.filter(enterprise__owner=request.user)
        .exclude(status='verified')
        .select_related('enterprise', 'compliance_item')
        .order_by('due_date')[:5]
    )
    active_schemes = SupportScheme.objects.filter(is_active=True)
    matched_schemes = []
    for scheme in active_schemes:
        eligible_units = [ent.name for ent in enterprises if scheme.matches_enterprise(ent)]
        if eligible_units:
            matched_schemes.append({'scheme': scheme, 'eligible_units': eligible_units})

    return render(
        request,
        'portal/dashboard.html',
        {
            'metrics': metrics,
            'enterprises': enterprises,
            'recent_apps': recent_apps,
            'upcoming_compliances': upcoming_compliances,
            'matched_schemes': matched_schemes[:4],
        },
    )


@login_required
def enterprise_list_create(request):
    if request.user.is_staff:
        enterprises = Enterprise.objects.select_related('owner').all()
        form = None
    else:
        enterprises = Enterprise.objects.filter(owner=request.user)
        if request.method == 'POST':
            form = EnterpriseForm(request.POST)
            if form.is_valid():
                ent = form.save(commit=False)
                ent.owner = request.user
                ent.save()
                _seed_compliance_for_enterprise(ent)
                messages.success(
                    request,
                    f'Enterprise "{ent.name}" registered and statutory compliance calendar auto-generated.',
                )
                return redirect('enterprises')
        else:
            form = EnterpriseForm()

    return render(
        request,
        'portal/enterprises.html',
        {'enterprises': enterprises, 'form': form},
    )


@login_required
def approvals_list(request):
    status_filter = request.GET.get('status', '').strip()
    search_q = request.GET.get('q', '').strip()

    if request.user.is_staff:
        qs = ApprovalApplication.objects.select_related('enterprise', 'category')
    else:
        qs = ApprovalApplication.objects.filter(enterprise__owner=request.user).select_related('enterprise', 'category')

    if status_filter:
        qs = qs.filter(status=status_filter)
    if search_q:
        qs = qs.filter(
            Q(application_code__icontains=search_q)
            | Q(project_title__icontains=search_q)
            | Q(enterprise__name__icontains=search_q)
            | Q(category__name__icontains=search_q)
        )

    return render(
        request,
        'portal/approvals_list.html',
        {
            'applications': qs,
            'status_filter': status_filter,
            'search_q': search_q,
        },
    )


@login_required
def approval_apply(request):
    if request.user.is_staff:
        messages.info(request, 'Officers review applications from the Officer Command Center.')
        return redirect('officer_dashboard')

    user_enterprises = Enterprise.objects.filter(owner=request.user)
    if not user_enterprises.exists():
        messages.warning(request, 'Please register at least one enterprise unit before applying for clearances.')
        return redirect('enterprises')

    categories = ApprovalCategory.objects.all()
    initial = {}
    cat_id = request.GET.get('category')
    if cat_id and cat_id.isdigit():
        initial['category'] = int(cat_id)

    if request.method == 'POST':
        form = ApprovalApplicationForm(request.POST, user=request.user)
        if form.is_valid():
            app_obj = form.save(commit=False)
            app_obj.status = 'submitted'
            app_obj.save()
            ApplicationAuditLog.objects.create(
                application=app_obj,
                actor=request.user,
                action='Application Submitted',
                notes=f'Filed under {app_obj.category.department} ({app_obj.category.sla_days}-day SLA).',
            )
            messages.success(
                request,
                f'Application {app_obj.application_code} submitted! SLA Target: {app_obj.sla_due_date}.',
            )
            return redirect('approval_detail', pk=app_obj.pk)
    else:
        form = ApprovalApplicationForm(user=request.user, initial=initial)

    return render(
        request,
        'portal/approval_apply.html',
        {'form': form, 'categories': categories},
    )


@login_required
def approval_detail(request, pk):
    app_obj = get_object_or_404(
        ApprovalApplication.objects.select_related('enterprise', 'category', 'reviewed_by'),
        pk=pk,
    )
    if not request.user.is_staff and app_obj.enterprise.owner != request.user:
        messages.error(request, 'You do not have permission to view that application.')
        return redirect('approvals_list')

    officer_form = None
    clarification_form = None

    if request.user.is_staff:
        if request.method == 'POST' and request.POST.get('action_type') == 'officer_decision':
            officer_form = OfficerApprovalDecisionForm(request.POST)
            if officer_form.is_valid():
                new_status = officer_form.cleaned_data['status']
                remarks = officer_form.cleaned_data['reviewer_remarks']
                app_obj.status = new_status
                app_obj.reviewer_remarks = remarks
                app_obj.reviewed_by = request.user
                if new_status in ('approved', 'rejected'):
                    app_obj.decided_at = timezone.now()
                app_obj.save()
                ApplicationAuditLog.objects.create(
                    application=app_obj,
                    actor=request.user,
                    action=f'Status changed to {app_obj.get_status_display()}',
                    notes=remarks,
                )
                messages.success(request, f'{app_obj.application_code} updated to {app_obj.get_status_display()}.')
                return redirect('approval_detail', pk=app_obj.pk)
        else:
            officer_form = OfficerApprovalDecisionForm(
                initial={'status': app_obj.status if app_obj.status != 'submitted' else 'under_review'}
            )
    elif app_obj.status == 'clarification_needed':
        if request.method == 'POST' and request.POST.get('action_type') == 'clarification_response':
            clarification_form = ApprovalClarificationResponseForm(request.POST)
            if clarification_form.is_valid():
                notes = clarification_form.cleaned_data['response_notes']
                app_obj.project_summary = f"{app_obj.project_summary}\n\n[Applicant Clarification]: {notes}"
                app_obj.status = 'under_review'
                app_obj.save()
                ApplicationAuditLog.objects.create(
                    application=app_obj,
                    actor=request.user,
                    action='Clarification Submitted',
                    notes=notes,
                )
                messages.success(request, 'Clarification submitted; application returned to Under Review.')
                return redirect('approval_detail', pk=app_obj.pk)
        else:
            clarification_form = ApprovalClarificationResponseForm()

    audit_logs = app_obj.audit_logs.select_related('actor').all()
    return render(
        request,
        'portal/approval_detail.html',
        {
            'application': app_obj,
            'audit_logs': audit_logs,
            'officer_form': officer_form,
            'clarification_form': clarification_form,
        },
    )


@login_required
def approval_certificate(request, pk):
    app_obj = get_object_or_404(
        ApprovalApplication.objects.select_related('enterprise', 'category', 'reviewed_by'),
        pk=pk,
        status='approved',
    )
    if not request.user.is_staff and app_obj.enterprise.owner != request.user:
        messages.error(request, 'Access denied.')
        return redirect('approvals_list')
    return render(request, 'portal/approval_certificate.html', {'application': app_obj})


@login_required
def compliance_center(request):
    status_filter = request.GET.get('status', '').strip()

    if request.method == 'POST':
        record_id = request.POST.get('record_id')
        record = get_object_or_404(ComplianceRecord, pk=record_id)
        action_mode = request.POST.get('action_mode')

        if action_mode == 'verify' and request.user.is_staff:
            record.status = 'verified'
            record.verified_by = request.user
            record.save()
            messages.success(request, f'Verified compliance filing {record.compliance_item.code} for {record.enterprise.name}.')
            return redirect('compliance_center')
        elif action_mode == 'flag_overdue' and request.user.is_staff:
            record.status = 'overdue'
            record.save()
            messages.warning(request, f'Flagged {record.compliance_item.code} as Overdue.')
            return redirect('compliance_center')
        elif not request.user.is_staff and record.enterprise.owner == request.user:
            form = ComplianceSubmissionForm(request.POST, instance=record)
            if form.is_valid():
                rec = form.save(commit=False)
                rec.status = 'submitted'
                rec.submitted_at = timezone.now()
                rec.save()
                messages.success(request, f'Submitted compliance return {rec.compliance_item.code} for verification.')
                return redirect('compliance_center')
            else:
                messages.error(request, 'Please provide a valid filing reference number to submit.')

    if request.user.is_staff:
        records = ComplianceRecord.objects.select_related('enterprise', 'compliance_item', 'verified_by')
    else:
        records = ComplianceRecord.objects.filter(enterprise__owner=request.user).select_related(
            'enterprise', 'compliance_item', 'verified_by'
        )

    today = timezone.localdate()
    if status_filter == 'overdue':
        records = records.filter(Q(status='overdue') | Q(status='pending', due_date__lt=today))
    elif status_filter == 'pending':
        records = records.filter(status='pending', due_date__gte=today)
    elif status_filter in ('submitted', 'verified'):
        records = records.filter(status=status_filter)

    sector_summary = get_compliance_summary_by_sector()
    return render(
        request,
        'portal/compliance.html',
        {
            'records': records,
            'status_filter': status_filter,
            'sector_summary': sector_summary,
            'submission_form': ComplianceSubmissionForm(),
        },
    )


def schemes_directory(request):
    search_q = request.GET.get('q', '').strip()
    support_type = request.GET.get('type', '').strip()

    schemes_rows = search_support_schemes_sql(search_q, support_type)
    user_enterprises = (
        list(Enterprise.objects.filter(owner=request.user))
        if request.user.is_authenticated and not request.user.is_staff
        else []
    )
    scheme_objs = {s.id: s for s in SupportScheme.objects.filter(is_active=True)}

    enriched_schemes = []
    for row in schemes_rows:
        obj = scheme_objs.get(row['id'])
        eligible_for = [ent.name for ent in user_enterprises if obj and obj.matches_enterprise(ent)]
        enriched_schemes.append({**row, 'eligible_for': eligible_for})

    my_scheme_apps = []
    if request.user.is_authenticated:
        if request.user.is_staff:
            my_scheme_apps = SchemeApplication.objects.select_related('enterprise', 'scheme')[:15]
        else:
            my_scheme_apps = SchemeApplication.objects.filter(
                enterprise__owner=request.user
            ).select_related('enterprise', 'scheme')

    support_types = ['Capital Subsidy', 'Green Grant', 'Tax Incentive', 'Skill Support', 'Export Rebate']
    return render(
        request,
        'portal/schemes.html',
        {
            'schemes': enriched_schemes,
            'my_scheme_apps': my_scheme_apps,
            'search_q': search_q,
            'support_type': support_type,
            'support_types': support_types,
            'disbursement_summary': get_scheme_disbursement_summary(),
        },
    )


@login_required
def scheme_apply(request, scheme_id):
    if request.user.is_staff:
        messages.info(request, 'Officers evaluate scheme applications in the Officer Command Center.')
        return redirect('officer_dashboard')

    scheme = get_object_or_404(SupportScheme, pk=scheme_id, is_active=True)
    if not Enterprise.objects.filter(owner=request.user).exists():
        messages.warning(request, 'Register an enterprise unit first before applying for government support.')
        return redirect('enterprises')

    if request.method == 'POST':
        form = SchemeApplicationForm(request.POST, user=request.user, scheme=scheme)
        if form.is_valid():
            sa = form.save(commit=False)
            sa.scheme = scheme
            sa.status = 'submitted'
            sa.save()
            messages.success(
                request,
                f'Support claim {sa.application_code} submitted for {scheme.title}.',
            )
            return redirect('schemes_directory')
    else:
        form = SchemeApplicationForm(user=request.user, scheme=scheme)

    return render(request, 'portal/scheme_apply.html', {'scheme': scheme, 'form': form})


@login_required
def support_tickets(request):
    if request.method == 'POST':
        if request.user.is_staff and request.POST.get('ticket_id'):
            ticket = get_object_or_404(SupportTicket, pk=request.POST.get('ticket_id'))
            resp_form = OfficerTicketResponseForm(request.POST)
            if resp_form.is_valid():
                ticket.status = resp_form.cleaned_data['status']
                ticket.officer_response = resp_form.cleaned_data['officer_response']
                ticket.save()
                messages.success(request, f'Ticket {ticket.ticket_code} updated.')
                return redirect('support_tickets')
        elif not request.user.is_staff:
            form = SupportTicketForm(request.POST, user=request.user)
            if form.is_valid():
                ticket = form.save(commit=False)
                ticket.user = request.user
                ticket.save()
                messages.success(request, f'Support ticket {ticket.ticket_code} logged with Facilitation Desk.')
                return redirect('support_tickets')
    else:
        form = None if request.user.is_staff else SupportTicketForm(user=request.user)

    if request.user.is_staff:
        tickets = SupportTicket.objects.select_related('user', 'enterprise')
    else:
        tickets = SupportTicket.objects.filter(user=request.user).select_related('enterprise')

    return render(
        request,
        'portal/tickets.html',
        {
            'tickets': tickets,
            'form': form,
            'officer_response_form': OfficerTicketResponseForm(),
        },
    )


@user_passes_test(is_officer)
def officer_dashboard(request):
    if request.method == 'POST' and request.POST.get('scheme_app_id'):
        sa = get_object_or_404(SchemeApplication, pk=request.POST.get('scheme_app_id'))
        form = OfficerSchemeDecisionForm(request.POST)
        if form.is_valid():
            sa.status = form.cleaned_data['status']
            sa.officer_notes = form.cleaned_data['officer_notes']
            sa.save()
            messages.success(request, f'Scheme request {sa.application_code} updated to {sa.get_status_display()}.')
            return redirect('officer_dashboard')

    kpis = get_portal_kpis()
    dept_metrics = get_department_performance()
    sector_compliance = get_compliance_summary_by_sector()
    scheme_summary = get_scheme_disbursement_summary()

    pending_apps = (
        ApprovalApplication.objects.filter(status__in=['submitted', 'under_review', 'clarification_needed'])
        .select_related('enterprise', 'category')
        .order_by('sla_due_date')
    )
    pending_compliances = (
        ComplianceRecord.objects.filter(status='submitted')
        .select_related('enterprise', 'compliance_item')
        .order_by('due_date')
    )
    scheme_apps = (
        SchemeApplication.objects.exclude(status__in=['disbursed', 'declined'])
        .select_related('enterprise', 'scheme')
        .order_by('-applied_at')
    )
    open_tickets = SupportTicket.objects.exclude(status='resolved').select_related('user', 'enterprise')
    registered_users = User.objects.order_by('-date_joined')[:20]

    return render(
        request,
        'portal/officer_dashboard.html',
        {
            'kpis': kpis,
            'dept_metrics': dept_metrics,
            'sector_compliance': sector_compliance,
            'scheme_summary': scheme_summary,
            'pending_apps': pending_apps,
            'pending_compliances': pending_compliances,
            'scheme_apps': scheme_apps,
            'open_tickets': open_tickets,
            'registered_users': registered_users,
            'scheme_decision_form': OfficerSchemeDecisionForm(),
        },
    )
