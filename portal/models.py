from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


SECTOR_CHOICES = [
    ('Manufacturing', 'Manufacturing'),
    ('Clean Energy', 'Clean Energy'),
    ('Food Processing', 'Food Processing'),
    ('Textiles', 'Textiles'),
    ('Pharmaceuticals', 'Pharmaceuticals'),
    ('IT & Electronics', 'IT & Electronics'),
    ('Logistics', 'Logistics'),
]

SCALE_CHOICES = [
    ('Micro', 'Micro Enterprise'),
    ('Small', 'Small Enterprise'),
    ('Medium', 'Medium Enterprise'),
    ('Large', 'Large Enterprise'),
]

APPROVAL_STATUS_CHOICES = [
    ('submitted', 'Submitted'),
    ('under_review', 'Under Review'),
    ('clarification_needed', 'Clarification Needed'),
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
]

FREQUENCY_CHOICES = [
    ('Monthly', 'Monthly'),
    ('Quarterly', 'Quarterly'),
    ('Annual', 'Annual'),
    ('One-Time', 'One-Time'),
]

COMPLIANCE_STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('submitted', 'Submitted for Verification'),
    ('verified', 'Verified'),
    ('overdue', 'Overdue'),
]

SUPPORT_TYPE_CHOICES = [
    ('Capital Subsidy', 'Capital Subsidy'),
    ('Green Grant', 'Green Grant'),
    ('Tax Incentive', 'Tax Incentive'),
    ('Skill Support', 'Skill Support'),
    ('Export Rebate', 'Export Rebate'),
]

SCHEME_STATUS_CHOICES = [
    ('submitted', 'Submitted'),
    ('evaluating', 'Under Evaluation'),
    ('sanctioned', 'Sanctioned'),
    ('disbursed', 'Disbursed'),
    ('declined', 'Declined'),
]

TICKET_CATEGORY_CHOICES = [
    ('Approval Delay', 'Approval Delay'),
    ('Compliance Query', 'Compliance Query'),
    ('Subsidy Guidance', 'Subsidy Guidance'),
    ('Technical Portal', 'Technical Portal'),
]

PRIORITY_CHOICES = [
    ('Low', 'Low'),
    ('Medium', 'Medium'),
    ('High', 'High'),
]

TICKET_STATUS_CHOICES = [
    ('open', 'Open'),
    ('in_progress', 'In Progress'),
    ('resolved', 'Resolved'),
]


class Enterprise(models.Model):
    """Registered industrial unit applying for approvals, compliance, and grants."""

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='enterprises')
    name = models.CharField(max_length=160)
    registration_number = models.CharField(max_length=60, unique=True)
    sector = models.CharField(max_length=40, choices=SECTOR_CHOICES)
    scale = models.CharField(max_length=20, choices=SCALE_CHOICES)
    district = models.CharField(max_length=80)
    investment_lakhs = models.DecimalField(max_digits=12, decimal_places=2)
    employees_count = models.PositiveIntegerField(default=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.registration_number})"


class ApprovalCategory(models.Model):
    """Catalog of statutory industrial clearances with guaranteed SLA timelines."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=140)
    department = models.CharField(max_length=120)
    sla_days = models.PositiveIntegerField(default=15)
    fee_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    required_documents = models.TextField(help_text='One document per line')
    description = models.TextField()

    class Meta:
        ordering = ['department', 'name']
        verbose_name_plural = 'Approval categories'

    def __str__(self):
        return f"{self.code} - {self.name}"

    def document_list(self):
        return [line.strip() for line in self.required_documents.splitlines() if line.strip()]


class ApprovalApplication(models.Model):
    """Single-window industrial approval request tracked against an SLA deadline."""

    application_code = models.CharField(max_length=30, unique=True, db_index=True)
    enterprise = models.ForeignKey(Enterprise, on_delete=models.CASCADE, related_name='applications')
    category = models.ForeignKey(ApprovalCategory, on_delete=models.PROTECT, related_name='applications')
    project_title = models.CharField(max_length=180)
    project_summary = models.TextField()
    checklist_confirmed = models.BooleanField(default=False)
    status = models.CharField(
        max_length=30,
        choices=APPROVAL_STATUS_CHOICES,
        default='submitted',
        db_index=True,
    )
    submitted_at = models.DateTimeField(default=timezone.now)
    sla_due_date = models.DateField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reviewed_applications',
    )
    reviewer_remarks = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-submitted_at']

    def save(self, *args, **kwargs):
        if not self.sla_due_date and self.category_id:
            base_date = self.submitted_at.date() if self.submitted_at else timezone.localdate()
            self.sla_due_date = base_date + timedelta(days=self.category.sla_days)
        if not self.application_code:
            prefix = timezone.localdate().strftime('IND-%Y')
            last_id = ApprovalApplication.objects.order_by('-id').values_list('id', flat=True).first() or 0
            self.application_code = f"{prefix}-{last_id + 1:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.application_code} ({self.project_title})"

    @property
    def is_sla_breached(self):
        if self.status in ('approved', 'rejected'):
            if self.decided_at:
                return self.decided_at.date() > self.sla_due_date
            return False
        return timezone.localdate() > self.sla_due_date


class ApplicationAuditLog(models.Model):
    """Immutable log of every state change and remark on an approval application."""

    application = models.ForeignKey(
        ApprovalApplication,
        on_delete=models.CASCADE,
        related_name='audit_logs',
    )
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.application.application_code}: {self.action}"


class ComplianceItem(models.Model):
    """Recurring or one-time regulatory compliance obligation."""

    code = models.CharField(max_length=25, unique=True)
    title = models.CharField(max_length=160)
    authority = models.CharField(max_length=120)
    frequency = models.CharField(max_length=20, choices=FREQUENCY_CHOICES)
    applicable_sectors = models.CharField(
        max_length=200,
        default='All',
        help_text='Comma-separated sectors or All',
    )
    penalty_note = models.CharField(max_length=200, blank=True)
    description = models.TextField()

    class Meta:
        ordering = ['authority', 'title']

    def __str__(self):
        return f"{self.code} - {self.title}"


class ComplianceRecord(models.Model):
    """Enterprise-specific compliance filing obligation and verification record."""

    enterprise = models.ForeignKey(Enterprise, on_delete=models.CASCADE, related_name='compliance_records')
    compliance_item = models.ForeignKey(ComplianceItem, on_delete=models.PROTECT, related_name='records')
    due_date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=COMPLIANCE_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    filing_reference = models.CharField(max_length=80, blank=True)
    evidence_notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='verified_compliances',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['due_date']

    def __str__(self):
        return f"{self.enterprise.name} - {self.compliance_item.code}"

    @property
    def effective_status(self):
        if self.status == 'pending' and self.due_date < timezone.localdate():
            return 'overdue'
        return self.status


class SupportScheme(models.Model):
    """Government financial subsidy, grant, or industrial support program."""

    code = models.CharField(max_length=25, unique=True)
    title = models.CharField(max_length=160)
    ministry = models.CharField(max_length=140)
    support_type = models.CharField(max_length=30, choices=SUPPORT_TYPE_CHOICES)
    eligible_scales = models.CharField(
        max_length=120,
        default='Micro,Small,Medium,Large',
        help_text='Comma-separated scales',
    )
    eligible_sectors = models.CharField(
        max_length=200,
        default='All',
        help_text='Comma-separated sectors or All',
    )
    max_benefit_lakhs = models.DecimalField(max_digits=10, decimal_places=2)
    deadline = models.DateField()
    description = models.TextField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['deadline', 'title']

    def __str__(self):
        return f"{self.code} - {self.title}"

    def matches_enterprise(self, enterprise):
        scales = [s.strip() for s in self.eligible_scales.split(',') if s.strip()]
        sectors = [s.strip() for s in self.eligible_sectors.split(',') if s.strip()]
        scale_ok = 'All' in scales or enterprise.scale in scales
        sector_ok = 'All' in sectors or enterprise.sector in sectors
        return scale_ok and sector_ok


class SchemeApplication(models.Model):
    """Application submitted by an enterprise for a government support scheme."""

    application_code = models.CharField(max_length=30, unique=True)
    enterprise = models.ForeignKey(Enterprise, on_delete=models.CASCADE, related_name='scheme_applications')
    scheme = models.ForeignKey(SupportScheme, on_delete=models.PROTECT, related_name='applications')
    requested_amount_lakhs = models.DecimalField(max_digits=10, decimal_places=2)
    justification = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=SCHEME_STATUS_CHOICES,
        default='submitted',
        db_index=True,
    )
    officer_notes = models.TextField(blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-applied_at']

    def save(self, *args, **kwargs):
        if not self.application_code:
            prefix = timezone.localdate().strftime('SUP-%Y')
            last_id = SchemeApplication.objects.order_by('-id').values_list('id', flat=True).first() or 0
            self.application_code = f"{prefix}-{last_id + 1:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.application_code} - {self.scheme.code}"


class SupportTicket(models.Model):
    """Advisory, grievance, or facilitation ticket for government officers."""

    ticket_code = models.CharField(max_length=30, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='support_tickets')
    enterprise = models.ForeignKey(
        Enterprise,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='tickets',
    )
    category = models.CharField(max_length=40, choices=TICKET_CATEGORY_CHOICES)
    subject = models.CharField(max_length=160)
    description = models.TextField()
    priority = models.CharField(max_length=15, choices=PRIORITY_CHOICES, default='Medium')
    status = models.CharField(
        max_length=20,
        choices=TICKET_STATUS_CHOICES,
        default='open',
        db_index=True,
    )
    officer_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.ticket_code:
            prefix = timezone.localdate().strftime('TKT-%Y')
            last_id = SupportTicket.objects.order_by('-id').values_list('id', flat=True).first() or 0
            self.ticket_code = f"{prefix}-{last_id + 1:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.ticket_code} - {self.subject}"
