-- Relational SQL analytical views for IndusClear Single-Window Portal
-- Applied to SQLite (db.sqlite3) database to expose standardized reporting views.

DROP VIEW IF EXISTS v_department_sla_metrics;
CREATE VIEW v_department_sla_metrics AS
SELECT
    c.department,
    COUNT(a.id) AS total_applications,
    SUM(CASE WHEN a.status = 'approved' THEN 1 ELSE 0 END) AS approved_applications,
    SUM(CASE WHEN a.status IN ('submitted', 'under_review', 'clarification_needed') THEN 1 ELSE 0 END) AS in_pipeline,
    ROUND(AVG(c.sla_days), 1) AS promised_sla_days,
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
    ) AS actual_avg_turnaround_days
FROM portal_approvalcategory c
LEFT JOIN portal_approvalapplication a ON a.category_id = c.id
GROUP BY c.department;

DROP VIEW IF EXISTS v_enterprise_compliance_health;
CREATE VIEW v_enterprise_compliance_health AS
SELECT
    e.id AS enterprise_id,
    e.name AS enterprise_name,
    e.sector,
    e.scale,
    COUNT(cr.id) AS total_obligations,
    SUM(CASE WHEN cr.status = 'verified' THEN 1 ELSE 0 END) AS verified_count,
    SUM(CASE WHEN cr.status = 'submitted' THEN 1 ELSE 0 END) AS awaiting_verification_count,
    SUM(
        CASE
            WHEN cr.status = 'overdue' OR (cr.status = 'pending' AND cr.due_date < date('now'))
            THEN 1 ELSE 0
        END
    ) AS overdue_count
FROM portal_enterprise e
LEFT JOIN portal_compliancerecord cr ON cr.enterprise_id = e.id
GROUP BY e.id, e.name, e.sector, e.scale;

DROP VIEW IF EXISTS v_scheme_utilization;
CREATE VIEW v_scheme_utilization AS
SELECT
    s.code,
    s.title,
    s.support_type,
    s.ministry,
    COUNT(sa.id) AS total_requests,
    COALESCE(
        SUM(CASE WHEN sa.status IN ('sanctioned', 'disbursed') THEN sa.requested_amount_lakhs ELSE 0 END),
        0
    ) AS total_sanctioned_lakhs
FROM portal_supportscheme s
LEFT JOIN portal_schemeapplication sa ON sa.scheme_id = s.id
GROUP BY s.id, s.code, s.title, s.support_type, s.ministry;
