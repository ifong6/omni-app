"""
Dashboard data-access functions.

Provides aggregated views of jobs, quotations, and job detail
for the finance dashboard endpoints.
"""

from typing import Any, Dict, List, Optional

from database.db_helper import safe_execute_query


def get_dashboard_jobs() -> List[Dict[str, Any]]:
    """Return all jobs with progress aggregates (quotation/invoice/payment counts)."""
    query = """
        SELECT j.id, j.job_no, c.name as client, j.title as project,
               j.status, j.created_at as date_created,
               COALESCE(qa.quotation_count, 0) as quotation_count,
               COALESCE(ia.invoice_count, 0) as invoice_count,
               COALESCE(ia.invoiced_amount, 0) as invoiced_amount,
               COALESCE(pa.paid_amount, 0) as paid_amount
        FROM "Finance".design_job j
        LEFT JOIN "Finance".company c ON j.company_id = c.id
        LEFT JOIN LATERAL (
          SELECT COUNT(DISTINCT quo_no) as quotation_count
          FROM "Finance".quotation q WHERE q.project_id = j.id
        ) qa ON true
        LEFT JOIN LATERAL (
          SELECT COUNT(*) as invoice_count, COALESCE(SUM(total_amount), 0) as invoiced_amount
          FROM "Finance".invoice i WHERE i.job_id = j.id
        ) ia ON true
        LEFT JOIN LATERAL (
          SELECT COALESCE(SUM(p.amount), 0) as paid_amount
          FROM "Finance".payment p
          JOIN "Finance".invoice i ON p.invoice_id = i.id
          WHERE i.job_id = j.id
        ) pa ON true
        ORDER BY j.created_at DESC
    """
    rows = safe_execute_query(query, operation_name="get_dashboard_jobs") or []
    result = []
    for row in rows:
        invoiced = row["invoiced_amount"]
        paid = row["paid_amount"]
        result.append({
            "id": row["id"],
            "job_no": row["job_no"],
            "client": row["client"],
            "project": row["project"],
            "status": row["status"],
            "date_created": row["date_created"],
            "progress": {
                "quotation_count": row["quotation_count"],
                "invoice_count": row["invoice_count"],
                "invoiced_amount": float(invoiced),
                "paid_amount": float(paid),
                "settled": invoiced > 0 and paid >= invoiced,
            },
        })
    return result


def get_dashboard_quotations() -> List[Dict[str, Any]]:
    """Return all quotations with client and project info."""
    query = """
        SELECT q.id, q.quo_no, c.name as client, j.title as project,
               q.status, q.date_issued, q.currency
        FROM "Finance".quotation q
        JOIN "Finance".design_job j ON q.project_id = j.id
        LEFT JOIN "Finance".company c ON j.company_id = c.id
        ORDER BY q.date_issued DESC
    """
    return safe_execute_query(query, operation_name="get_dashboard_quotations") or []


def get_job_detail(job_id: int) -> Optional[Dict[str, Any]]:
    """
    Return a single job with nested company, quotations, invoices
    (each with items and payments).  Returns None when job_id not found.
    """
    # Q1 - Job + company
    job_rows = safe_execute_query(
        """
        SELECT j.*, c.id as company_pk, c.company_id as company_code,
               c.name as company_name, c.region, c.contact_name,
               c.phone, c.email, c.address
        FROM "Finance".design_job j
        LEFT JOIN "Finance".company c ON j.company_id = c.id
        WHERE j.id = %s
        """,
        params=(job_id,),
        operation_name="get_job_detail:job",
    ) or []

    if not job_rows:
        return None

    job_row = job_rows[0]

    # Build company sub-object (may be None if no company linked)
    company = None
    if job_row.get("company_pk"):
        company = {
            "id": job_row["company_pk"],
            "company_id": job_row.get("company_code"),
            "name": job_row.get("company_name"),
            "region": job_row.get("region"),
            "contact_name": job_row.get("contact_name"),
            "phone": job_row.get("phone"),
            "email": job_row.get("email"),
            "address": job_row.get("address"),
        }

    job = {
        "id": job_row["id"],
        "job_no": job_row["job_no"],
        "title": job_row["title"],
        "status": job_row["status"],
        "start_date": job_row.get("start_date"),
        "notes": job_row.get("notes"),
        "quote_status": job_row.get("quote_status"),
        "invoice_status": job_row.get("invoice_status"),
        "receipt_status": job_row.get("receipt_status"),
        "created_at": job_row.get("created_at"),
        "updated_at": job_row.get("updated_at"),
        "company": company,
    }

    # Q2 - Quotations
    quotations = safe_execute_query(
        """
        SELECT * FROM "Finance".quotation
        WHERE project_id = %s
        ORDER BY date_issued DESC
        """,
        params=(job_id,),
        operation_name="get_job_detail:quotations",
    ) or []

    # Q3 - Invoices
    invoices = safe_execute_query(
        """
        SELECT * FROM "Finance".invoice
        WHERE job_id = %s
        ORDER BY date_issued DESC
        """,
        params=(job_id,),
        operation_name="get_job_detail:invoices",
    ) or []

    invoice_ids = [inv["id"] for inv in invoices]

    items_by_invoice: Dict[int, list] = {}
    payments_by_invoice: Dict[int, list] = {}

    if invoice_ids:
        placeholders = ", ".join(["%s"] * len(invoice_ids))

        # Q4 - Invoice items
        items = safe_execute_query(
            f"""
            SELECT * FROM "Finance".invoice_item
            WHERE invoice_id IN ({placeholders})
            ORDER BY id
            """,
            params=tuple(invoice_ids),
            operation_name="get_job_detail:invoice_items",
        ) or []
        for item in items:
            items_by_invoice.setdefault(item["invoice_id"], []).append(item)

        # Q5 - Payments
        payments = safe_execute_query(
            f"""
            SELECT * FROM "Finance".payment
            WHERE invoice_id IN ({placeholders})
            ORDER BY payment_date DESC
            """,
            params=tuple(invoice_ids),
            operation_name="get_job_detail:payments",
        ) or []
        for pay in payments:
            payments_by_invoice.setdefault(pay["invoice_id"], []).append(pay)

    # Nest items and payments into each invoice
    for inv in invoices:
        inv["items"] = items_by_invoice.get(inv["id"], [])
        inv["payments"] = payments_by_invoice.get(inv["id"], [])

    job["quotations"] = quotations
    job["invoices"] = invoices
    return job
