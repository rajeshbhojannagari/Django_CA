from django.contrib import admin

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


@admin.register(Enterprise)
class EnterpriseAdmin(admin.ModelAdmin):
    list_display = ('name', 'registration_number', 'sector', 'scale', 'district', 'owner')
    list_filter = ('sector', 'scale')
    search_fields = ('name', 'registration_number', 'district')


@admin.register(ApprovalCategory)
class ApprovalCategoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'department', 'sla_days', 'fee_amount')
    list_filter = ('department',)
    search_fields = ('code', 'name', 'department')


@admin.register(ApprovalApplication)
class ApprovalApplicationAdmin(admin.ModelAdmin):
    list_display = ('application_code', 'project_title', 'enterprise', 'category', 'status', 'sla_due_date')
    list_filter = ('status', 'category__department')
    search_fields = ('application_code', 'project_title', 'enterprise__name')


@admin.register(ApplicationAuditLog)
class ApplicationAuditLogAdmin(admin.ModelAdmin):
    list_display = ('application', 'actor', 'action', 'created_at')
    list_filter = ('action',)


@admin.register(ComplianceItem)
class ComplianceItemAdmin(admin.ModelAdmin):
    list_display = ('code', 'title', 'authority', 'frequency')
    list_filter = ('authority', 'frequency')


@admin.register(ComplianceRecord)
class ComplianceRecordAdmin(admin.ModelAdmin):
    list_display = ('enterprise', 'compliance_item', 'due_date', 'status', 'filing_reference')
    list_filter = ('status', 'compliance_item__authority')


@admin.register(SupportScheme)
class SupportSchemeAdmin(admin.ModelAdmin):
    list_display = ('code', 'title', 'ministry', 'support_type', 'max_benefit_lakhs', 'deadline', 'is_active')
    list_filter = ('support_type', 'is_active')


@admin.register(SchemeApplication)
class SchemeApplicationAdmin(admin.ModelAdmin):
    list_display = ('application_code', 'enterprise', 'scheme', 'requested_amount_lakhs', 'status')
    list_filter = ('status', 'scheme__support_type')


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('ticket_code', 'subject', 'category', 'priority', 'status', 'created_at')
    list_filter = ('status', 'priority', 'category')
