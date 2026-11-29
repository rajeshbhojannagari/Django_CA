from django.db import connection


def _dictfetchall(cursor):
    """Convert raw SQL cursor rows into a list of dictionaries keyed by column name."""
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def get_portal_kpis():
    """Return high-level efficiency metrics computed directly via SQL aggregations."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_applications,
                SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
                SUM(CASE WHEN status IN ('submitted', 'under_review', 'clarification_needed') THEN 1 ELSE 0 END) AS active_count,
                COALESCE(
                    ROUND(
                        AVG(
                            CASE
                                WHEN decided_at IS NOT NULL
                                THEN MAX(julianday(decided_at) - julianday(submitted_at), 0.5)
                            END
                        ),
                        1
                    ),
                    0
                ) AS avg_turnaround_days,
                COALESCE(
                    ROUND(
                        100.0 * SUM(
                            CASE
                                WHEN status IN ('approved', 'rejected')
                                     AND decided_at IS NOT NULL
                                     AND date(decided_at) <= sla_due_date
                                THEN 1
                                ELSE 0
                            END
                        ) / NULLIF(
                            SUM(CASE WHEN status IN ('approved', 'rejected') AND decided_at IS NOT NULL THEN 1 ELSE 0 END),
                            0
                        ),
                        1
                    ),
                    100.0
                ) AS sla_on_time_pct
            FROM portal_approvalapplication;
            """
        )
        approval_row = _dictfetchall(cursor)[0]

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_compliance,
                SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END) AS verified_compliance,
                SUM(
                    CASE
                        WHEN status = 'overdue' OR (status = 'pending' AND due_date < date('now'))
                        THEN 1 ELSE 0
                    END
                ) AS overdue_compliance
            FROM portal_compliancerecord;
            """
        )
        compliance_row = _dictfetchall(cursor)[0]

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_scheme_apps,
                COALESCE(
                    SUM(CASE WHEN status IN ('sanctioned', 'disbursed') THEN requested_amount_lakhs ELSE 0 END),
                    0
                ) AS sanctioned_lakhs
            FROM portal_schemeapplication;
            """
        )
        scheme_row = _dictfetchall(cursor)[0]

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_enterprises
            FROM portal_enterprise;
            """
        )
        enterprise_row = _dictfetchall(cursor)[0]

    total_comp = compliance_row['total_compliance'] or 0
    verified_comp = compliance_row['verified_compliance'] or 0
    compliance_rate = round((verified_comp * 100.0 / total_comp), 1) if total_comp else 0.0

    return {
        'total_applications': approval_row['total_applications'] or 0,
        'approved_count': approval_row['approved_count'] or 0,
        'active_count': approval_row['active_count'] or 0,
        'avg_turnaround_days': approval_row['avg_turnaround_days'] or 0.0,
        'sla_on_time_pct': approval_row['sla_on_time_pct'] or 0.0,
        'total_compliance': total_comp,
        'verified_compliance': verified_comp,
        'overdue_compliance': compliance_row['overdue_compliance'] or 0,
        'compliance_rate': compliance_rate,
        'total_scheme_apps': scheme_row['total_scheme_apps'] or 0,
        'sanctioned_lakhs': round(float(scheme_row['sanctioned_lakhs'] or 0), 2),
        'total_enterprises': enterprise_row['total_enterprises'] or 0,
    }


def get_department_performance():
    """Return SQL-aggregated clearance metrics grouped by approving department."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                c.department AS department,
                COUNT(a.id) AS total_apps,
                SUM(CASE WHEN a.status = 'approved' THEN 1 ELSE 0 END) AS approved_apps,
                SUM(CASE WHEN a.status IN ('submitted', 'under_review', 'clarification_needed') THEN 1 ELSE 0 END) AS pending_apps,
                ROUND(AVG(c.sla_days), 0) AS target_sla_days,
                COALESCE(
                    ROUND(
                        AVG(
                            CASE
                                WHEN a.decided_at IS NOT NULL
                                THEN MAX(julianday(a.decided_at) - julianday(a.submitted_at), 0.5)
                            END
                        ),
                        1
                    ),
                    0
                ) AS avg_days
            FROM portal_approvalcategory c
            LEFT JOIN portal_approvalapplication a ON a.category_id = c.id
            GROUP BY c.department
            ORDER BY total_apps DESC, c.department ASC;
            """
        )
        return _dictfetchall(cursor)


def get_compliance_summary_by_sector():
    """Aggregate compliance filing statuses across industrial sectors using SQL."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                e.sector AS sector,
                COUNT(cr.id) AS total_filings,
                SUM(CASE WHEN cr.status = 'verified' THEN 1 ELSE 0 END) AS verified_count,
                SUM(CASE WHEN cr.status = 'submitted' THEN 1 ELSE 0 END) AS submitted_count,
                SUM(
                    CASE
                        WHEN cr.status = 'overdue' OR (cr.status = 'pending' AND cr.due_date < date('now'))
                        THEN 1 ELSE 0
                    END
                ) AS overdue_count
            FROM portal_enterprise e
            JOIN portal_compliancerecord cr ON cr.enterprise_id = e.id
            GROUP BY e.sector
            ORDER BY overdue_count DESC, total_filings DESC;
            """
        )
        return _dictfetchall(cursor)


def get_scheme_disbursement_summary():
    """Aggregate government support scheme uptake and sanctioned amounts via SQL."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                s.support_type AS support_type,
                COUNT(DISTINCT s.id) AS scheme_count,
                COUNT(sa.id) AS application_count,
                COALESCE(
                    SUM(CASE WHEN sa.status IN ('sanctioned', 'disbursed') THEN sa.requested_amount_lakhs ELSE 0 END),
                    0
                ) AS sanctioned_lakhs
            FROM portal_supportscheme s
            LEFT JOIN portal_schemeapplication sa ON sa.scheme_id = s.id
            WHERE s.is_active = 1
            GROUP BY s.support_type
            ORDER BY sanctioned_lakhs DESC, scheme_count DESC;
            """
        )
        return _dictfetchall(cursor)


def get_user_dashboard_metrics(user_id):
    """Compute enterprise-owner KPIs using parameterized SQL queries."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM portal_enterprise WHERE owner_id = %s) AS enterprise_count,
                (
                    SELECT COUNT(*)
                    FROM portal_approvalapplication a
                    JOIN portal_enterprise e ON e.id = a.enterprise_id
                    WHERE e.owner_id = %s
                ) AS total_approvals,
                (
                    SELECT COUNT(*)
                    FROM portal_approvalapplication a
                    JOIN portal_enterprise e ON e.id = a.enterprise_id
                    WHERE e.owner_id = %s AND a.status = 'approved'
                ) AS approved_approvals,
                (
                    SELECT COUNT(*)
                    FROM portal_approvalapplication a
                    JOIN portal_enterprise e ON e.id = a.enterprise_id
                    WHERE e.owner_id = %s AND a.status = 'clarification_needed'
                ) AS action_required_approvals,
                (
                    SELECT COUNT(*)
                    FROM portal_compliancerecord cr
                    JOIN portal_enterprise e ON e.id = cr.enterprise_id
                    WHERE e.owner_id = %s
                      AND (cr.status = 'overdue' OR (cr.status = 'pending' AND cr.due_date < date('now')))
                ) AS overdue_compliances,
                (
                    SELECT COUNT(*)
                    FROM portal_compliancerecord cr
                    JOIN portal_enterprise e ON e.id = cr.enterprise_id
                    WHERE e.owner_id = %s AND cr.status = 'pending' AND cr.due_date >= date('now')
                ) AS pending_compliances,
                (
                    SELECT COALESCE(SUM(sa.requested_amount_lakhs), 0)
                    FROM portal_schemeapplication sa
                    JOIN portal_enterprise e ON e.id = sa.enterprise_id
                    WHERE e.owner_id = %s AND sa.status IN ('sanctioned', 'disbursed')
                ) AS sanctioned_support_lakhs,
                (
                    SELECT COUNT(*)
                    FROM portal_supportticket
                    WHERE user_id = %s AND status != 'resolved'
                ) AS open_tickets;
            """,
            [user_id] * 8,
        )
        return _dictfetchall(cursor)[0]


def search_support_schemes_sql(search_term='', support_type=''):
    """Parameterized SQL search across active government support schemes."""
    clauses = ['is_active = 1']
    params = []

    if search_term:
        like_term = f"%{search_term.strip()}%"
        clauses.append('(title LIKE %s OR ministry LIKE %s OR description LIKE %s OR code LIKE %s)')
        params.extend([like_term, like_term, like_term, like_term])

    if support_type:
        clauses.append('support_type = %s')
        params.append(support_type)

    where_sql = ' AND '.join(clauses)
    query = f"""
        SELECT
            id,
            code,
            title,
            ministry,
            support_type,
            eligible_scales,
            eligible_sectors,
            max_benefit_lakhs,
            deadline,
            description
        FROM portal_supportscheme
        WHERE {where_sql}
        ORDER BY deadline ASC, title ASC;
    """
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return _dictfetchall(cursor)
