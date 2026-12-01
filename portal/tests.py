from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from portal.management.commands.seed_portal import apply_sql_views
from portal.models import (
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
from portal.sql_queries import (
    get_compliance_summary_by_sector,
    get_department_performance,
    get_portal_kpis,
    get_scheme_disbursement_summary,
    get_user_dashboard_metrics,
    search_support_schemes_sql,
)


class IndusClearWorkflowTests(TestCase):
    def setUp(self):
        self.applicant = User.objects.create_user(
            username='ind_user',
            password='Password123!',
            email='ind@example.com',
            first_name='Riya',
            last_name='Sen',
        )
        self.other_user = User.objects.create_user(
            username='other_user',
            password='Password123!',
            email='other@example.com',
        )
        self.officer = User.objects.create_user(
            username='gov_officer',
            password='Password123!',
            email='officer@example.com',
            is_staff=True,
        )

        self.enterprise = Enterprise.objects.create(
            owner=self.applicant,
            name='TerraCraft Manufacturing',
            registration_number='UDYAM-MH-01-998877',
            sector='Manufacturing',
            scale='Small',
            district='Nashik Industrial Park',
            investment_lakhs=Decimal('150.00'),
            employees_count=42,
        )

        self.category = ApprovalCategory.objects.create(
            code='FIRE-NOC',
            name='Fire Safety NOC',
            department='Fire & Emergency Services',
            sla_days=10,
            fee_amount=Decimal('4000.00'),
            required_documents='Hydrant Schematic\nExtinguisher Plan',
            description='Fast-track fire safety clearance.',
        )

        self.comp_mfg = ComplianceItem.objects.create(
            code='CMP-MFG-01',
            title='Effluent Return',
            authority='Pollution Control Board',
            frequency='Quarterly',
            applicable_sectors='Manufacturing,Textiles',
            description='Quarterly ETP return.',
        )
        self.comp_all = ComplianceItem.objects.create(
            code='CMP-ALL-01',
            title='Safety Audit',
            authority='Safety Directorate',
            frequency='Annual',
            applicable_sectors='All',
            description='Annual safety inspection.',
        )

        self.scheme = SupportScheme.objects.create(
            code='SCH-CAP-10',
            title='Smart Factory Subsidy',
            ministry='Ministry of Industry',
            support_type='Capital Subsidy',
            eligible_scales='Micro,Small,Medium',
            eligible_sectors='Manufacturing,Clean Energy',
            max_benefit_lakhs=Decimal('25.00'),
            deadline=timezone.localdate() + timedelta(days=60),
            description='Capital equipment support.',
            is_active=True,
        )

    def test_public_pages_and_sql_search(self):
        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'Single-Window Industrial Approvals')

        schemes_resp = self.client.get(reverse('schemes_directory'), {'q': 'Factory', 'type': 'Capital Subsidy'})
        self.assertEqual(schemes_resp.status_code, 200)
        self.assertContains(schemes_resp, 'Smart Factory Subsidy')

        rows = search_support_schemes_sql('Factory', 'Capital Subsidy')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['code'], 'SCH-CAP-10')

    def test_enterprise_registration_auto_generates_compliance(self):
        self.client.login(username='ind_user', password='Password123!')
        resp = self.client.post(
            reverse('enterprises'),
            {
                'name': 'Solaris CleanTech',
                'registration_number': 'UDYAM-GJ-02-112233',
                'sector': 'Clean Energy',
                'scale': 'Micro',
                'district': 'Surat',
                'investment_lakhs': '75.00',
                'employees_count': 18,
            },
        )
        self.assertRedirects(resp, reverse('enterprises'))
        new_ent = Enterprise.objects.get(registration_number='UDYAM-GJ-02-112233')
        # Should receive CMP-ALL-01 (All) but not CMP-MFG-01 (Manufacturing,Textiles)
        records = ComplianceRecord.objects.filter(enterprise=new_ent)
        self.assertEqual(records.count(), 1)
        self.assertEqual(records.first().compliance_item.code, 'CMP-ALL-01')

    def test_end_to_end_approval_lifecycle_and_certificate(self):
        self.client.login(username='ind_user', password='Password123!')
        apply_resp = self.client.post(
            reverse('approval_apply'),
            {
                'enterprise': self.enterprise.pk,
                'category': self.category.pk,
                'project_title': 'New Assembly Bay Fire Line',
                'project_summary': 'Adding dual sprinkler riser.',
                'checklist_confirmed': True,
            },
        )
        app = ApprovalApplication.objects.get(project_title='New Assembly Bay Fire Line')
        self.assertRedirects(apply_resp, reverse('approval_detail', args=[app.pk]))
        self.assertEqual(app.sla_due_date, app.submitted_at.date() + timedelta(days=10))
        self.assertEqual(ApplicationAuditLog.objects.filter(application=app).count(), 1)

        # Other applicant cannot inspect or approve
        self.client.login(username='other_user', password='Password123!')
        forbidden_resp = self.client.get(reverse('approval_detail', args=[app.pk]))
        self.assertRedirects(forbidden_resp, reverse('approvals_list'))

        # Officer requests clarification
        self.client.login(username='gov_officer', password='Password123!')
        self.client.post(
            reverse('approval_detail', args=[app.pk]),
            {
                'action_type': 'officer_decision',
                'status': 'clarification_needed',
                'reviewer_remarks': 'Attach pump pressure curve.',
            },
        )
        app.refresh_from_db()
        self.assertEqual(app.status, 'clarification_needed')

        # Applicant responds to clarification
        self.client.login(username='ind_user', password='Password123!')
        self.client.post(
            reverse('approval_detail', args=[app.pk]),
            {
                'action_type': 'clarification_response',
                'response_notes': 'Pump curve #PC-99 attached.',
            },
        )
        app.refresh_from_db()
        self.assertEqual(app.status, 'under_review')

        # Officer approves application
        self.client.login(username='gov_officer', password='Password123!')
        self.client.post(
            reverse('approval_detail', args=[app.pk]),
            {
                'action_type': 'officer_decision',
                'status': 'approved',
                'reviewer_remarks': 'All safety requirements satisfied.',
            },
        )
        app.refresh_from_db()
        self.assertEqual(app.status, 'approved')
        self.assertIsNotNone(app.decided_at)

        # Applicant can print/view official certificate
        self.client.login(username='ind_user', password='Password123!')
        cert_resp = self.client.get(reverse('approval_certificate', args=[app.pk]))
        self.assertEqual(cert_resp.status_code, 200)
        self.assertContains(cert_resp, app.application_code)

    def test_compliance_submission_and_officer_verification(self):
        rec = ComplianceRecord.objects.create(
            enterprise=self.enterprise,
            compliance_item=self.comp_mfg,
            due_date=timezone.localdate() + timedelta(days=5),
            status='pending',
        )
        self.client.login(username='ind_user', password='Password123!')
        self.client.post(
            reverse('compliance_center'),
            {
                'record_id': rec.pk,
                'filing_reference': 'PCB-2026-5001',
                'evidence_notes': 'ETP lab report uploaded.',
            },
        )
        rec.refresh_from_db()
        self.assertEqual(rec.status, 'submitted')
        self.assertEqual(rec.filing_reference, 'PCB-2026-5001')

        self.client.login(username='gov_officer', password='Password123!')
        self.client.post(
            reverse('compliance_center'),
            {'record_id': rec.pk, 'action_mode': 'verify'},
        )
        rec.refresh_from_db()
        self.assertEqual(rec.status, 'verified')
        self.assertEqual(rec.verified_by, self.officer)

    def test_scheme_eligibility_validation_and_sql_views(self):
        self.assertTrue(self.scheme.matches_enterprise(self.enterprise))
        self.client.login(username='ind_user', password='Password123!')

        # Reject claim above max_benefit_lakhs (25.00)
        bad_resp = self.client.post(
            reverse('scheme_apply', args=[self.scheme.pk]),
            {
                'enterprise': self.enterprise.pk,
                'requested_amount_lakhs': '40.00',
                'justification': 'CNC purchase',
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertEqual(SchemeApplication.objects.count(), 0)

        # Accept valid claim
        ok_resp = self.client.post(
            reverse('scheme_apply', args=[self.scheme.pk]),
            {
                'enterprise': self.enterprise.pk,
                'requested_amount_lakhs': '20.00',
                'justification': 'CNC machining line upgrade',
            },
        )
        self.assertRedirects(ok_resp, reverse('schemes_directory'))
        self.assertEqual(SchemeApplication.objects.count(), 1)

        # Support ticket flow
        self.client.post(
            reverse('support_tickets'),
            {
                'enterprise': self.enterprise.pk,
                'category': 'Subsidy Guidance',
                'priority': 'Medium',
                'subject': 'Tranche release timeline',
                'description': 'When is first tranche released?',
            },
        )
        self.assertEqual(SupportTicket.objects.count(), 1)

        # Verify SQL analytics functions & views execute cleanly
        apply_sql_views()
        kpis = get_portal_kpis()
        self.assertEqual(kpis['total_enterprises'], 1)
        self.assertEqual(len(get_department_performance()), 1)
        self.assertEqual(len(get_scheme_disbursement_summary()), 1)
        self.assertIsInstance(get_compliance_summary_by_sector(), list)
        user_metrics = get_user_dashboard_metrics(self.applicant.id)
        self.assertEqual(user_metrics['open_tickets'], 1)

        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM v_department_sla_metrics;')
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_officer_dashboard_requires_staff(self):
        self.client.login(username='ind_user', password='Password123!')
        resp = self.client.get(reverse('officer_dashboard'))
        self.assertEqual(resp.status_code, 302)

        self.client.login(username='gov_officer', password='Password123!')
        resp_ok = self.client.get(reverse('officer_dashboard'))
        self.assertEqual(resp_ok.status_code, 200)

    def test_forgot_password_reset_flow(self):
        login_resp = self.client.get(reverse('login'))
        self.assertContains(login_resp, reverse('forgot_password'))

        # Unknown username fails validation
        bad_resp = self.client.post(
            reverse('forgot_password'),
            {'username': 'does_not_exist', 'new_password': 'NewStrongPassword1!'},
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, 'No account found with that username.')

        # Valid username + new password resets password and allows login
        ok_resp = self.client.post(
            reverse('forgot_password'),
            {'username': 'ind_user', 'new_password': 'NewStrongPassword1!'},
        )
        self.assertRedirects(ok_resp, reverse('login'))
        self.assertFalse(self.client.login(username='ind_user', password='Password123!'))
        self.assertTrue(self.client.login(username='ind_user', password='NewStrongPassword1!'))
