from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone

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


def apply_sql_views():
    sql_path = Path(__file__).resolve().parents[2] / 'sql' / 'schema_views.sql'
    if not sql_path.exists():
        return
    sql_script = sql_path.read_text(encoding='utf-8')
    statements = [stmt.strip() for stmt in sql_script.split(';') if stmt.strip()]
    with connection.cursor() as cursor:
        for stmt in statements:
            cursor.execute(stmt)


class Command(BaseCommand):
    help = 'Seed realistic industrial approvals, compliance items, support schemes, and apply SQL views.'

    def handle(self, *args, **options):
        apply_sql_views()

        applicant, _ = User.objects.get_or_create(
            username='applicant',
            defaults={
                'email': 'applicant@apexindustrials.example',
                'first_name': 'Aarav',
                'last_name': 'Mehta',
                'is_staff': False,
            },
        )
        applicant.set_password('demo1234')
        applicant.save()

        officer, _ = User.objects.get_or_create(
            username='officer',
            defaults={
                'email': 'officer@indusclear.gov.example',
                'first_name': 'Priya',
                'last_name': 'Nair',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        officer.is_staff = True
        officer.is_superuser = True
        officer.set_password('officer1234')
        officer.save()

        enterprises_data = [
            {
                'owner': applicant,
                'name': 'Apex Precision Components Pvt Ltd',
                'registration_number': 'UDYAM-MH-04-0018294',
                'sector': 'Manufacturing',
                'scale': 'Medium',
                'district': 'Pune Industrial Corridor',
                'investment_lakhs': Decimal('420.00'),
                'employees_count': 86,
            },
            {
                'owner': applicant,
                'name': 'Helios CleanGrid Solar Systems',
                'registration_number': 'UDYAM-GJ-09-0045120',
                'sector': 'Clean Energy',
                'scale': 'Small',
                'district': 'Vadodara Green Zone',
                'investment_lakhs': Decimal('185.50'),
                'employees_count': 34,
            },
        ]
        enterprises = {}
        for item in enterprises_data:
            ent, _ = Enterprise.objects.get_or_create(
                registration_number=item['registration_number'],
                defaults=item,
            )
            enterprises[ent.registration_number] = ent

        categories_data = [
            {
                'code': 'ENV-CLR',
                'name': 'Consent to Establish & Environmental Clearance',
                'department': 'State Pollution Control Board',
                'sla_days': 21,
                'fee_amount': Decimal('12500.00'),
                'required_documents': 'Site Layout & Zoning Map\nEffluent & Emission Control Plan\nLand Ownership / Lease Deed',
                'description': 'Unified environmental consent covering air, water, and hazardous waste norms under single-window verification.',
            },
            {
                'code': 'FAC-LIC',
                'name': 'Factory Plan Approval & Operating License',
                'department': 'Directorate of Industrial Safety',
                'sla_days': 15,
                'fee_amount': Decimal('7500.00'),
                'required_documents': 'Machinery & Floor Plan Blueprint\nVentilation & Emergency Exit Layout\nStructural Stability Certificate',
                'description': 'Statutory approval of industrial building layout, machinery placement, and occupational safety standards.',
            },
            {
                'code': 'FIRE-NOC',
                'name': 'Fire Prevention & Life Safety NOC',
                'department': 'Fire & Emergency Services',
                'sla_days': 10,
                'fee_amount': Decimal('4000.00'),
                'required_documents': 'Hydrant & Sprinkler Schematic\nFire Extinguisher Placement Schedule\nElectrical Safety Audit Report',
                'description': 'Fast-track clearance verifying fire detection, suppression systems, and emergency evacuation readiness.',
            },
            {
                'code': 'PWR-CON',
                'name': 'High-Tension Industrial Power Connection',
                'department': 'Industrial Power Utility Board',
                'sla_days': 12,
                'fee_amount': Decimal('9000.00'),
                'required_documents': 'Sanctioned Load Requirement Sheet\nTransformer Earthing Diagram\nFactory Registration Proof',
                'description': 'Priority feeder allocation and HT metering sanction for industrial estates and manufacturing units.',
            },
            {
                'code': 'EXP-REG',
                'name': 'Industrial Export & Customs Facilitation Permit',
                'department': 'Directorate of Industries & Trade',
                'sla_days': 7,
                'fee_amount': Decimal('2500.00'),
                'required_documents': 'Enterprise Udyam Certificate\nProduct HS Code Schedule\nBank Realisation Undertaking',
                'description': 'Streamlined export readiness clearance enabling duty drawback and trade corridor priority.',
            },
        ]
        categories = {}
        for item in categories_data:
            cat, _ = ApprovalCategory.objects.update_or_create(code=item['code'], defaults=item)
            categories[cat.code] = cat

        now = timezone.now()
        today = timezone.localdate()

        apps_data = [
            {
                'application_code': 'IND-2026-0001',
                'enterprise': enterprises['UDYAM-MH-04-0018294'],
                'category': categories['ENV-CLR'],
                'project_title': 'CNC Machining & Zero-Liquid-Discharge Line Expansion',
                'project_summary': 'Addition of closed-loop coolant recovery and 12 automated CNC cells in Plot B-14.',
                'checklist_confirmed': True,
                'status': 'approved',
                'submitted_at': now - timedelta(days=14),
                'sla_due_date': today + timedelta(days=7),
                'decided_at': now - timedelta(days=4),
                'reviewed_by': officer,
                'reviewer_remarks': 'Zero-liquid-discharge design verified. Approved within 10 days against 21-day SLA.',
            },
            {
                'application_code': 'IND-2026-0002',
                'enterprise': enterprises['UDYAM-MH-04-0018294'],
                'category': categories['FIRE-NOC'],
                'project_title': 'Bay-2 Automated Sprinkler & Smoke Extraction Upgrade',
                'project_summary': 'Installation of Class-A/B dual suppression lines and pressurized fire escape corridor.',
                'checklist_confirmed': True,
                'status': 'under_review',
                'submitted_at': now - timedelta(days=5),
                'sla_due_date': today + timedelta(days=5),
                'decided_at': None,
                'reviewed_by': officer,
                'reviewer_remarks': 'Site inspection scheduled; hydraulic pressure test sheet under verification.',
            },
            {
                'application_code': 'IND-2026-0003',
                'enterprise': enterprises['UDYAM-GJ-09-0045120'],
                'category': categories['FAC-LIC'],
                'project_title': 'Solar Micro-Inverter Assembly Plant Commissioning',
                'project_summary': 'ESD-protected assembly floor for 50 MW/year micro-inverter production.',
                'checklist_confirmed': True,
                'status': 'clarification_needed',
                'submitted_at': now - timedelta(days=8),
                'sla_due_date': today + timedelta(days=7),
                'decided_at': None,
                'reviewed_by': officer,
                'reviewer_remarks': 'Please upload updated structural load certificate for rooftop solar test rig.',
            },
            {
                'application_code': 'IND-2026-0004',
                'enterprise': enterprises['UDYAM-GJ-09-0045120'],
                'category': categories['PWR-CON'],
                'project_title': '450 kVA Industrial Feeder & Net-Metering Sanction',
                'project_summary': 'Dedicated 11kV transformer connection with bi-directional metering for test lab.',
                'checklist_confirmed': True,
                'status': 'approved',
                'submitted_at': now - timedelta(days=11),
                'sla_due_date': today + timedelta(days=1),
                'decided_at': now - timedelta(days=3),
                'reviewed_by': officer,
                'reviewer_remarks': 'Feeder capacity confirmed and bi-directional meter approved.',
            },
            {
                'application_code': 'IND-2026-0005',
                'enterprise': enterprises['UDYAM-MH-04-0018294'],
                'category': categories['EXP-REG'],
                'project_title': 'EU & ASEAN Precision Gear Export Corridor Permit',
                'project_summary': 'Export registration for precision automotive transmission assemblies.',
                'checklist_confirmed': True,
                'status': 'submitted',
                'submitted_at': now - timedelta(days=1),
                'sla_due_date': today + timedelta(days=6),
                'decided_at': None,
                'reviewed_by': None,
                'reviewer_remarks': '',
            },
        ]
        for item in apps_data:
            app_obj, created = ApprovalApplication.objects.update_or_create(
                application_code=item['application_code'],
                defaults=item,
            )
            if created:
                ApplicationAuditLog.objects.create(
                    application=app_obj,
                    actor=app_obj.enterprise.owner,
                    action='Application Submitted',
                    notes='Single-window application submitted with verified document checklist.',
                )
                if app_obj.status != 'submitted':
                    ApplicationAuditLog.objects.create(
                        application=app_obj,
                        actor=officer,
                        action=f"Status updated to {app_obj.get_status_display()}",
                        notes=app_obj.reviewer_remarks,
                    )

        compliance_items_data = [
            {
                'code': 'CMP-ENV-QTR',
                'title': 'Quarterly Effluent & Ambient Air Monitoring Return',
                'authority': 'State Pollution Control Board',
                'frequency': 'Quarterly',
                'applicable_sectors': 'Manufacturing,Pharmaceuticals,Textiles,Food Processing',
                'penalty_note': 'Late filing attracts INR 5,000/week environmental compensation.',
                'description': 'Submit accredited lab test values for stack emissions, ETP outlet BOD/COD, and noise levels.',
            },
            {
                'code': 'CMP-SAF-ANN',
                'title': 'Annual Occupational Safety & Machinery Audit',
                'authority': 'Directorate of Industrial Safety',
                'frequency': 'Annual',
                'applicable_sectors': 'All',
                'penalty_note': 'Non-compliance may suspend factory license renewal.',
                'description': 'Third-party safety engineer certification covering pressure vessels, hoists, and PPE logs.',
            },
            {
                'code': 'CMP-FIRE-HYD',
                'title': 'Semi-Annual Fire Drill & Hydrant Readiness Log',
                'authority': 'Fire & Emergency Services',
                'frequency': 'Quarterly',
                'applicable_sectors': 'All',
                'penalty_note': 'Mandatory for Fire NOC continuity.',
                'description': 'Record pressure test readings, extinguisher refill dates, and employee evacuation drill summary.',
            },
            {
                'code': 'CMP-ENR-GRN',
                'title': 'Clean Energy Production & Battery Disposal Declaration',
                'authority': 'Ministry of New & Renewable Energy Desk',
                'frequency': 'Annual',
                'applicable_sectors': 'Clean Energy,IT & Electronics',
                'penalty_note': 'Required to retain Green Grant eligibility.',
                'description': 'Annual disclosure of e-waste recycler tie-ups and clean energy generation metrics.',
            },
        ]
        comp_items = {}
        for item in compliance_items_data:
            ci, _ = ComplianceItem.objects.update_or_create(code=item['code'], defaults=item)
            comp_items[ci.code] = ci

        records_data = [
            (
                enterprises['UDYAM-MH-04-0018294'],
                comp_items['CMP-ENV-QTR'],
                today - timedelta(days=5),
                'overdue',
                '',
                '',
                None,
                None,
            ),
            (
                enterprises['UDYAM-MH-04-0018294'],
                comp_items['CMP-SAF-ANN'],
                today + timedelta(days=18),
                'submitted',
                'SAF-2026-8812',
                'Uploaded certified safety audit report #SA-409 by Empaneled Auditor.',
                now - timedelta(days=2),
                None,
            ),
            (
                enterprises['UDYAM-MH-04-0018294'],
                comp_items['CMP-FIRE-HYD'],
                today + timedelta(days=40),
                'verified',
                'FIR-2026-3104',
                'Hydrant pressure 7.2 bar verified; evacuation drill completed in 3m 40s.',
                now - timedelta(days=12),
                officer,
            ),
            (
                enterprises['UDYAM-GJ-09-0045120'],
                comp_items['CMP-ENR-GRN'],
                today + timedelta(days=12),
                'pending',
                '',
                '',
                None,
                None,
            ),
            (
                enterprises['UDYAM-GJ-09-0045120'],
                comp_items['CMP-SAF-ANN'],
                today + timedelta(days=25),
                'verified',
                'SAF-2026-7741',
                'ESD & assembly floor safety inspection cleared.',
                now - timedelta(days=9),
                officer,
            ),
        ]
        for ent, ci, due, status, ref, notes, sub_at, ver_by in records_data:
            ComplianceRecord.objects.update_or_create(
                enterprise=ent,
                compliance_item=ci,
                defaults={
                    'due_date': due,
                    'status': status,
                    'filing_reference': ref,
                    'evidence_notes': notes,
                    'submitted_at': sub_at,
                    'verified_by': ver_by,
                },
            )

        schemes_data = [
            {
                'code': 'SCH-CAP-25',
                'title': 'MSME Smart Manufacturing Capital Subsidy',
                'ministry': 'Ministry of Industry & Commerce',
                'support_type': 'Capital Subsidy',
                'eligible_scales': 'Micro,Small,Medium',
                'eligible_sectors': 'Manufacturing,Food Processing,Textiles,IT & Electronics',
                'max_benefit_lakhs': Decimal('50.00'),
                'deadline': today + timedelta(days=90),
                'description': '25% capital subsidy on CNC, robotics, and Industry 4.0 quality-control equipment.',
                'is_active': True,
            },
            {
                'code': 'SCH-GRN-40',
                'title': 'Green Industrial Transition & ZLD Grant',
                'ministry': 'Ministry of Environment & Clean Tech',
                'support_type': 'Green Grant',
                'eligible_scales': 'Micro,Small,Medium,Large',
                'eligible_sectors': 'All',
                'max_benefit_lakhs': Decimal('35.00'),
                'deadline': today + timedelta(days=120),
                'description': 'Up to 40% grant for rooftop solar, zero-liquid-discharge plants, and energy-efficient boilers.',
                'is_active': True,
            },
            {
                'code': 'SCH-SKL-15',
                'title': 'Industrial Workforce Upskilling Reimbursement',
                'ministry': 'Department of Skill Development',
                'support_type': 'Skill Support',
                'eligible_scales': 'Micro,Small,Medium',
                'eligible_sectors': 'All',
                'max_benefit_lakhs': Decimal('15.00'),
                'deadline': today + timedelta(days=60),
                'description': 'Reimburses 75% of certified technical training fees for newly hired shop-floor technicians.',
                'is_active': True,
            },
            {
                'code': 'SCH-EXP-20',
                'title': 'Export Market Access & Freight Rebate',
                'ministry': 'Directorate of Foreign Trade',
                'support_type': 'Export Rebate',
                'eligible_scales': 'Small,Medium',
                'eligible_sectors': 'Manufacturing,Textiles,Pharmaceuticals,Clean Energy',
                'max_benefit_lakhs': Decimal('20.00'),
                'deadline': today + timedelta(days=75),
                'description': 'Subsidizes international quality certification (CE/UL) and container freight for MSME exporters.',
                'is_active': True,
            },
        ]
        schemes = {}
        for item in schemes_data:
            sch, _ = SupportScheme.objects.update_or_create(code=item['code'], defaults=item)
            schemes[sch.code] = sch

        scheme_apps_data = [
            {
                'application_code': 'SUP-2026-0001',
                'enterprise': enterprises['UDYAM-MH-04-0018294'],
                'scheme': schemes['SCH-CAP-25'],
                'requested_amount_lakhs': Decimal('32.50'),
                'justification': 'Procurement of 4 five-axis CNC machining centers and inline CMM inspection.',
                'status': 'sanctioned',
                'officer_notes': 'Eligible under MSME Smart Manufacturing tier; first tranche sanctioned.',
            },
            {
                'application_code': 'SUP-2026-0002',
                'enterprise': enterprises['UDYAM-GJ-09-0045120'],
                'scheme': schemes['SCH-GRN-40'],
                'requested_amount_lakhs': Decimal('18.00'),
                'justification': '120 kW rooftop solar micro-grid & battery test-bench heat recovery.',
                'status': 'evaluating',
                'officer_notes': 'Technical appraisal in progress with Renewable Energy Desk.',
            },
        ]
        for item in scheme_apps_data:
            SchemeApplication.objects.update_or_create(
                application_code=item['application_code'],
                defaults=item,
            )

        tickets_data = [
            {
                'ticket_code': 'TKT-2026-0001',
                'user': applicant,
                'enterprise': enterprises['UDYAM-GJ-09-0045120'],
                'category': 'Approval Delay',
                'subject': 'Clarification format for rooftop solar test rig structural report',
                'description': 'Can we submit a digital structural certificate signed by an empanelled chartered engineer for IND-2026-0003?',
                'priority': 'High',
                'status': 'in_progress',
                'officer_response': 'Yes, digitally signed PDF reference number from any empanelled structural engineer is accepted.',
            },
            {
                'ticket_code': 'TKT-2026-0002',
                'user': applicant,
                'enterprise': enterprises['UDYAM-MH-04-0018294'],
                'category': 'Subsidy Guidance',
                'subject': 'Combining Green Grant with Smart Manufacturing Subsidy',
                'description': 'Can ZLD equipment under Bay-2 be claimed separately under SCH-GRN-40?',
                'priority': 'Medium',
                'status': 'resolved',
                'officer_response': 'Confirmed: non-overlapping ZLD capital line items are eligible under SCH-GRN-40.',
            },
        ]
        for item in tickets_data:
            SupportTicket.objects.update_or_create(
                ticket_code=item['ticket_code'],
                defaults=item,
            )

        self.stdout.write(self.style.SUCCESS('Seeded IndusClear database and applied SQL views successfully.'))
