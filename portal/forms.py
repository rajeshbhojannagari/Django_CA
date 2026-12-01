from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password

from .models import (
    ApprovalApplication,
    ComplianceRecord,
    Enterprise,
    SchemeApplication,
    SupportTicket,
)


class ApplicantRegistrationForm(UserCreationForm):
    first_name = forms.CharField(max_length=80, required=True)
    last_name = forms.CharField(max_length=80, required=True)
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')


class ForgotPasswordResetForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'placeholder': 'Enter your username'}),
    )
    new_password = forms.CharField(
        required=True,
        label='New Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter your new password'}),
    )

    def clean(self):
        cleaned_data = super().clean()
        username = cleaned_data.get('username', '').strip()
        new_password = cleaned_data.get('new_password')

        if username:
            user = User.objects.filter(username=username).first()
            if user is None:
                self.add_error('username', 'No account found with that username.')
            else:
                cleaned_data['user'] = user
                if new_password:
                    validate_password(new_password, user=user)
        return cleaned_data


class EnterpriseForm(forms.ModelForm):
    class Meta:
        model = Enterprise
        fields = (
            'name',
            'registration_number',
            'sector',
            'scale',
            'district',
            'investment_lakhs',
            'employees_count',
        )
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g., Nova Precision Manufacturing Pvt Ltd'}),
            'registration_number': forms.TextInput(attrs={'placeholder': 'e.g., UDYAM-KA-01-0091823'}),
            'district': forms.TextInput(attrs={'placeholder': 'e.g., Bengaluru Industrial Estate'}),
        }


class ApprovalApplicationForm(forms.ModelForm):
    checklist_confirmed = forms.BooleanField(
        required=True,
        label='I confirm all statutory documents listed for this clearance are ready and accurate.',
    )

    class Meta:
        model = ApprovalApplication
        fields = ('enterprise', 'category', 'project_title', 'project_summary', 'checklist_confirmed')
        widgets = {
            'project_title': forms.TextInput(attrs={'placeholder': 'e.g., Automated Packaging Line Expansion'}),
            'project_summary': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Describe facility scope, capacity, and safety/environmental measures...'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields['enterprise'].queryset = Enterprise.objects.filter(owner=user)


class ApprovalClarificationResponseForm(forms.Form):
    response_notes = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Provide requested clarification or updated compliance details...'}),
        label='Clarification Response',
    )


class OfficerApprovalDecisionForm(forms.Form):
    DECISION_CHOICES = [
        ('under_review', 'Mark Under Review'),
        ('clarification_needed', 'Request Clarification'),
        ('approved', 'Approve Clearance'),
        ('rejected', 'Reject Application'),
    ]
    status = forms.ChoiceField(choices=DECISION_CHOICES)
    reviewer_remarks = forms.CharField(
        required=True,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Enter inspection findings, conditions, or decision rationale...'}),
        label='Official Remarks',
    )


class ComplianceSubmissionForm(forms.ModelForm):
    class Meta:
        model = ComplianceRecord
        fields = ('filing_reference', 'evidence_notes')
        widgets = {
            'filing_reference': forms.TextInput(attrs={'placeholder': 'e.g., PCB-2026-4491'}),
            'evidence_notes': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Summary of test report, lab certificate, or audit log...'}),
        }

    def clean_filing_reference(self):
        ref = self.cleaned_data.get('filing_reference', '').strip()
        if not ref:
            raise forms.ValidationError('Please enter a valid filing or certificate reference number.')
        return ref


class SchemeApplicationForm(forms.ModelForm):
    class Meta:
        model = SchemeApplication
        fields = ('enterprise', 'requested_amount_lakhs', 'justification')
        widgets = {
            'justification': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Explain capital/equipment deployment, expected jobs, or green impact...'}),
        }

    def __init__(self, *args, user=None, scheme=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.scheme = scheme
        if user is not None:
            self.fields['enterprise'].queryset = Enterprise.objects.filter(owner=user)

    def clean_requested_amount_lakhs(self):
        amount = self.cleaned_data['requested_amount_lakhs']
        if amount <= 0:
            raise forms.ValidationError('Requested benefit must be greater than zero.')
        if self.scheme and amount > self.scheme.max_benefit_lakhs:
            raise forms.ValidationError(
                f'Requested amount cannot exceed the scheme cap of {self.scheme.max_benefit_lakhs} Lakhs.'
            )
        return amount


class OfficerSchemeDecisionForm(forms.Form):
    STATUS_CHOICES = [
        ('evaluating', 'Under Evaluation'),
        ('sanctioned', 'Sanction Grant/Subsidy'),
        ('disbursed', 'Mark Disbursed'),
        ('declined', 'Decline Request'),
    ]
    status = forms.ChoiceField(choices=STATUS_CHOICES)
    officer_notes = forms.CharField(
        required=True,
        widget=forms.Textarea(attrs={'rows': 2, 'placeholder': 'Sanction memo or evaluation note...'}),
    )


class SupportTicketForm(forms.ModelForm):
    class Meta:
        model = SupportTicket
        fields = ('enterprise', 'category', 'priority', 'subject', 'description')
        widgets = {
            'subject': forms.TextInput(attrs={'placeholder': 'Brief summary of your query or bottleneck'}),
            'description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Include application or compliance code if applicable...'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields['enterprise'].queryset = Enterprise.objects.filter(owner=user)
            self.fields['enterprise'].required = False


class OfficerTicketResponseForm(forms.Form):
    STATUS_CHOICES = [
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
    ]
    status = forms.ChoiceField(choices=STATUS_CHOICES)
    officer_response = forms.CharField(
        required=True,
        widget=forms.Textarea(attrs={'rows': 2, 'placeholder': 'Provide official advisory guidance or resolution steps...'}),
    )
