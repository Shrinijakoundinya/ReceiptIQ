"""Comprehensive Phase 6 tests for Expense Analytics, Financial Correctness, Exports, and Multi-Tenant Isolation."""

import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import io
import json
from typing import Optional
import uuid
from fastapi.testclient import TestClient
from app.main import app
from tests.fixtures import create_synthetic_image


def _create_tenant_client(prefix: str = "analytics_user") -> tuple[TestClient, dict]:
    """Registers an isolated tenant user and returns an authenticated TestClient."""
    c = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@receiptiq.local"
    res = c.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": f"Tenant {prefix}",
        },
    )
    assert res.status_code == 201
    data = res.json()
    c.headers["Authorization"] = f"Bearer {data['access_token']}"
    return c, data["user"]


def _create_receipt_with_state(
    client: TestClient,
    merchant_name: str,
    total: str,
    tx_date: str,
    currency: str = "USD",
    category_slug: Optional[str] = "food-and-dining",
    subtotal: Optional[str] = None,
    tax: Optional[str] = "0.00",
    status: str = "approved",
    merchant_address: Optional[str] = None,
    receipt_number: Optional[str] = None,
) -> str:
    """Helper to upload, correct, and transition a receipt to approved, needs_review, or rejected."""
    img_bytes = create_synthetic_image(f"{merchant_name}\nTOTAL {total}")
    files = {"file": ("receipt.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    up_res = client.post("/api/v1/receipts/upload", files=files)
    assert up_res.status_code == 201
    receipt_id = up_res.json()["receipt_id"]

    eff_sub = subtotal if subtotal is not None else total
    corr_payload = {
        "merchant_name": merchant_name,
        "merchant_address": merchant_address,
        "transaction_date": tx_date,
        "currency": currency,
        "receipt_number": receipt_number,
        "subtotal": eff_sub,
        "tax": tax,
        "discount": "0.00",
        "tip": "0.00",
        "total": total,
        "line_items": [
            {
                "description": "Item 1",
                "quantity": "1.00",
                "unit_price": eff_sub,
                "line_total": eff_sub,
            }
        ],
        "category_slug": category_slug,
        "notes": "Test fixture setup",
    }
    corr_res = client.put(f"/api/v1/receipts/{receipt_id}/correct", json=corr_payload)
    assert corr_res.status_code == 200

    if status == "approved":
        app_res = client.post(
            f"/api/v1/receipts/{receipt_id}/approve",
            json={"notes": "Approved in test"},
        )
        assert app_res.status_code == 200
    elif status == "rejected":
        rej_res = client.post(
            f"/api/v1/receipts/{receipt_id}/reject",
            json={"reason": "Duplicate or invalid", "notes": "Rejected in test"},
        )
        assert rej_res.status_code == 200

    return receipt_id


def test_empty_database_behavior(client):
    """5. Empty database behavior for a brand-new user returns zeroed Decimal metrics gracefully."""
    ov = client.get("/api/v1/analytics/overview")
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["primary_currency"] == "USD"
    assert ov_data["total_approved_expenses"] == "0.00"
    assert ov_data["approved_receipt_count"] == 0
    assert ov_data["average_approved_amount"] == "0.00"
    assert ov_data["pending_review_count"] == 0
    assert ov_data["rejected_count"] == 0
    assert ov_data["current_month_spending"] == "0.00"
    assert ov_data["previous_month_spending"] == "0.00"
    assert ov_data["mom_change_amount"] == "0.00"
    assert ov_data["mom_change_percentage"] is None

    mo = client.get("/api/v1/analytics/monthly-spending?months=4")
    assert mo.status_code == 200
    mo_data = mo.json()
    assert len(mo_data["items"]) == 4
    assert all(p["total_amount"] == "0.00" and p["receipt_count"] == 0 for p in mo_data["items"])

    cat = client.get("/api/v1/analytics/category-breakdown")
    assert cat.status_code == 200
    assert cat.json()["total_spending"] == "0.00"
    assert cat.json()["items"] == []

    mer = client.get("/api/v1/analytics/top-merchants")
    assert mer.status_code == 200
    assert mer.json()["items"] == []

    rec = client.get("/api/v1/analytics/recent-expenses")
    assert rec.status_code == 200
    assert rec.json()["total"] == 0
    assert rec.json()["items"] == []


def test_overview_calculations_and_pending_rejected_exclusion(client):
    """1 & 8. Overview calculations, MoM change, and strict exclusion of pending/rejected receipts."""
    today = datetime.now(timezone.utc).date()
    curr_month_date = today.replace(day=1).isoformat()
    prev_month_end = today.replace(day=1) - timedelta(days=1)
    prev_month_date = prev_month_end.replace(day=1).isoformat()

    # Approved receipts in current month: 120.50 + 79.50 = 200.00
    _create_receipt_with_state(client, "Alpha Cafe", "120.50", curr_month_date, status="approved")
    _create_receipt_with_state(client, "Beta Books", "79.50", curr_month_date, status="approved")

    # Approved receipt in previous month: 100.00
    _create_receipt_with_state(client, "Gamma Grocer", "100.00", prev_month_date, status="approved")

    # Pending review receipt (must NOT be included in approved total)
    _create_receipt_with_state(client, "Pending Vendor", "500.00", curr_month_date, status="needs_review")

    # Rejected receipt (must NOT be included in approved total)
    _create_receipt_with_state(client, "Rejected Vendor", "999.00", curr_month_date, status="rejected")

    ov = client.get("/api/v1/analytics/overview")
    assert ov.status_code == 200
    data = ov.json()

    # Approved total = 120.50 + 79.50 + 100.00 = 300.00 across 3 approved receipts (average = 100.00)
    assert data["total_approved_expenses"] == "300.00"
    assert data["approved_receipt_count"] == 3
    assert data["average_approved_amount"] == "100.00"
    assert data["pending_review_count"] == 1
    assert data["rejected_count"] == 1
    assert data["current_month_spending"] == "200.00"
    assert data["previous_month_spending"] == "100.00"
    assert data["mom_change_amount"] == "100.00"
    assert data["mom_change_percentage"] == "100.00"


def test_monthly_spending_with_zero_spend_months_and_trends(client):
    """2. Monthly spending aggregation and date-based spending trends including zero-spending months."""
    _create_receipt_with_state(client, "Jan Store", "50.25", "2026-01-15", status="approved")
    _create_receipt_with_state(client, "Jan Store 2", "49.75", "2026-01-20", status="approved")
    # Feb 2026 intentionally has 0 spending
    _create_receipt_with_state(client, "Mar Store", "175.40", "2026-03-10", status="approved")

    res = client.get("/api/v1/analytics/monthly-spending?start_date=2026-01-01&end_date=2026-03-31")
    assert res.status_code == 200
    data = res.json()
    assert data["total_in_range"] == "275.40"
    items = data["items"]
    assert len(items) == 3

    assert items[0]["month"] == "2026-01"
    assert items[0]["total_amount"] == "100.00"
    assert items[0]["receipt_count"] == 2

    assert items[1]["month"] == "2026-02"
    assert items[1]["total_amount"] == "0.00"
    assert items[1]["receipt_count"] == 0

    assert items[2]["month"] == "2026-03"
    assert items[2]["total_amount"] == "175.40"
    assert items[2]["receipt_count"] == 1

    # Also verify /spending-trends daily and weekly
    trends_res = client.get(
        "/api/v1/analytics/spending-trends?granularity=daily&start_date=2026-01-14&end_date=2026-01-16"
    )
    assert trends_res.status_code == 200
    t_items = trends_res.json()["items"]
    assert len(t_items) == 3
    assert t_items[0]["period"] == "2026-01-14" and t_items[0]["total_amount"] == "0.00"
    assert t_items[1]["period"] == "2026-01-15" and t_items[1]["total_amount"] == "50.25"
    assert t_items[2]["period"] == "2026-01-16" and t_items[2]["total_amount"] == "0.00"


def test_category_breakdown_and_top_merchants(client):
    """3 & 4. Category breakdown percentages (including uncategorized) and top merchant rankings."""
    _create_receipt_with_state(
        client, "Cloud Host Inc", "150.00", "2026-05-10", category_slug="utilities", status="approved"
    )
    _create_receipt_with_state(
        client, "Cloud Host Inc", "50.00", "2026-05-12", category_slug="utilities", status="approved"
    )
    _create_receipt_with_state(
        client, "Bistro 55", "100.00", "2026-05-15", category_slug="food-and-dining", status="approved"
    )
    _create_receipt_with_state(
        client, "Mystery Kiosk", "100.00", "2026-05-18", category_slug=None, status="approved"
    )

    # Category breakdown: Total = 400.00 -> utilities = 200.00 (50.00%), food-and-dining = 100.00 (25.00%), Uncategorized = 100.00 (25.00%)
    cat_res = client.get("/api/v1/analytics/category-breakdown")
    assert cat_res.status_code == 200
    cat_data = cat_res.json()
    assert cat_data["total_spending"] == "400.00"
    by_slug = {i["category_slug"]: i for i in cat_data["items"]}
    assert by_slug["utilities"]["total_amount"] == "200.00"
    assert by_slug["utilities"]["percentage"] == "50.00"
    assert by_slug["utilities"]["receipt_count"] == 2
    assert by_slug["food-and-dining"]["total_amount"] == "100.00"
    assert by_slug["food-and-dining"]["percentage"] == "25.00"
    assert by_slug["uncategorized"]["total_amount"] == "100.00"
    assert by_slug["uncategorized"]["percentage"] == "25.00"

    # Top merchants with limit=2
    mer_res = client.get("/api/v1/analytics/top-merchants?limit=2")
    assert mer_res.status_code == 200
    mer_items = mer_res.json()["items"]
    assert len(mer_items) == 2
    assert mer_items[0]["merchant_name"] == "Cloud Host Inc"
    assert mer_items[0]["total_amount"] == "200.00"
    assert mer_items[0]["receipt_count"] == 2
    assert mer_items[0]["average_amount"] == "100.00"
    assert mer_items[0]["percentage_of_currency_total"] == "50.00"


def test_date_range_boundaries_and_multi_currency_isolation(client):
    """6 & 7. Date-range boundaries and multiple currencies isolated without cross-currency summation."""
    _create_receipt_with_state(client, "US Vendor 1", "100.00", "2026-06-01", currency="USD")
    _create_receipt_with_state(client, "US Vendor 2", "150.00", "2026-06-15", currency="USD")
    _create_receipt_with_state(client, "EU Vendor 1", "80.00", "2026-06-10", currency="EUR")

    # Overview without currency filter must NOT add 250 USD + 80 EUR into 330!
    ov_res = client.get("/api/v1/analytics/overview")
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert set(ov["available_currencies"]) == {"USD", "EUR"}
    assert ov["primary_currency"] == "USD"
    assert ov["total_approved_expenses"] == "250.00"
    assert ov["total_approved_count_all_currencies"] == 3

    by_curr = {c["currency"]: c for c in ov["by_currency"]}
    assert by_curr["USD"]["total_approved_expenses"] == "250.00"
    assert by_curr["USD"]["approved_receipt_count"] == 2
    assert by_curr["EUR"]["total_approved_expenses"] == "80.00"
    assert by_curr["EUR"]["approved_receipt_count"] == 1

    # Explicit currency filter = EUR
    ov_eur = client.get("/api/v1/analytics/overview?currency=EUR").json()
    assert ov_eur["primary_currency"] == "EUR"
    assert ov_eur["total_approved_expenses"] == "80.00"

    # Date boundary filter: 2026-06-01 to 2026-06-10 inclusive -> only US Vendor 1 (100.00 USD)
    ov_bounded = client.get(
        "/api/v1/analytics/overview?start_date=2026-06-01&end_date=2026-06-10&currency=USD"
    ).json()
    assert ov_bounded["total_approved_expenses"] == "100.00"
    assert ov_bounded["approved_receipt_count"] == 1


def test_human_corrections_reflected_and_no_double_counting(client):
    """9 & 10. Human corrections update analytics and multiple correction versions never double-count."""
    receipt_id = _create_receipt_with_state(
        client, "Initial Merchant", "40.00", "2026-07-10", category_slug="meals", status="approved"
    )

    # Apply correction v2 and v3 on the same receipt, then re-approve
    for new_total, new_merchant in [("65.00", "Corrected V2"), ("95.50", "Final Corrected V3")]:
        corr_res = client.put(
            f"/api/v1/receipts/{receipt_id}/correct",
            json={
                "merchant_name": new_merchant,
                "transaction_date": "2026-07-10",
                "currency": "USD",
                "subtotal": new_total,
                "tax": "0.00",
                "discount": "0.00",
                "tip": "0.00",
                "total": new_total,
                "line_items": [
                    {
                        "description": "Updated Item",
                        "quantity": "1.00",
                        "unit_price": new_total,
                        "line_total": new_total,
                    }
                ],
                "category_slug": "travel",
            },
        )
        assert corr_res.status_code == 200

    app_res = client.post(f"/api/v1/receipts/{receipt_id}/approve", json={"notes": "Re-approved V3"})
    assert app_res.status_code == 200

    # Verify overview counts the receipt ONCE with v3 total 95.50
    ov = client.get("/api/v1/analytics/overview").json()
    assert ov["approved_receipt_count"] == 1
    assert ov["total_approved_expenses"] == "95.50"

    # Verify top merchants shows "Final Corrected V3"
    mer = client.get("/api/v1/analytics/top-merchants").json()
    assert len(mer["items"]) == 1
    assert mer["items"][0]["merchant_name"] == "Final Corrected V3"
    assert mer["items"][0]["total_amount"] == "95.50"

    # Verify recent expenses reflects corrected status
    rec = client.get("/api/v1/analytics/recent-expenses").json()
    assert rec["total"] == 1
    assert rec["items"][0]["merchant_name"] == "Final Corrected V3"
    assert rec["items"][0]["category_slug"] == "travel"
    assert rec["items"][0]["is_corrected"] is True


def test_exports_csv_json_summary_and_formula_injection_protection(client):
    """11, 12, 13 & 14. CSV/JSON/Summary exports, filtering, and formula-injection neutralization."""
    # Receipt 1: Normal approved receipt
    _create_receipt_with_state(
        client,
        "Safe Supplies LLC",
        "110.00",
        "2026-08-05",
        currency="USD",
        category_slug="shopping",
        subtotal="100.00",
        tax="10.00",
        status="approved",
        receipt_number="INV-801",
    )

    # Receipt 2: Malicious formula-injection merchant & address
    _create_receipt_with_state(
        client,
        "=CMD|' /C calc'!A0",
        "50.00",
        "2026-08-12",
        currency="USD",
        category_slug="groceries",
        status="approved",
        merchant_address="+SUM(1,1)",
        receipt_number="@MALICIOUS",
    )

    # 1. Test /api/v1/exports/receipts.csv
    csv_res = client.get("/api/v1/exports/receipts.csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "receiptiq_receipts_export.csv" in csv_res.headers["content-disposition"]

    reader = list(csv.DictReader(io.StringIO(csv_res.text)))
    assert len(reader) == 2

    mal_row = next(r for r in reader if "CMD" in r["merchant_name"])
    # Must be prefixed with single quote to prevent spreadsheet execution
    assert mal_row["merchant_name"].startswith("'=CMD")
    assert mal_row["merchant_address"].startswith("'+SUM")
    assert mal_row["receipt_number"].startswith("'@MALICIOUS")

    safe_row = next(r for r in reader if r["merchant_name"] == "Safe Supplies LLC")
    assert safe_row["total_amount"] == "110.00"
    assert safe_row["subtotal"] == "100.00"
    assert safe_row["tax"] == "10.00"
    assert safe_row["currency"] == "USD"

    # 2. Test export filtering by category
    filtered_csv = client.get("/api/v1/exports/receipts.csv?category=shopping")
    filtered_rows = list(csv.DictReader(io.StringIO(filtered_csv.text)))
    assert len(filtered_rows) == 1
    assert filtered_rows[0]["merchant_name"] == "Safe Supplies LLC"

    # 3. Test /api/v1/exports/receipts.json
    json_res = client.get("/api/v1/exports/receipts.json")
    assert json_res.status_code == 200
    assert "application/json" in json_res.headers["content-type"]
    jdata = json_res.json()
    assert jdata["schema_version"] == "1.0"
    assert jdata["record_count"] == 2
    assert jdata["currency_totals"][0]["currency"] == "USD"
    assert jdata["currency_totals"][0]["approved_total"] == "160.00"
    assert len(jdata["receipts"]) == 2

    # 4. Test /api/v1/exports/summary.csv
    sum_res = client.get("/api/v1/exports/summary.csv")
    assert sum_res.status_code == 200
    sum_rows = list(csv.DictReader(io.StringIO(sum_res.text)))
    assert len(sum_rows) == 2
    totals_by_cat = {r["category"]: r for r in sum_rows}
    assert totals_by_cat["Shopping"]["total_amount_sum"] == "110.00"
    assert totals_by_cat["Groceries"]["total_amount_sum"] == "50.00"


def test_cross_tenant_analytics_and_export_isolation():
    """15 & 16. Strict cross-tenant isolation across all analytics and export endpoints."""
    client_a, _ = _create_tenant_client("tenant_a")
    client_b, _ = _create_tenant_client("tenant_b")

    # Tenant A creates a large approved receipt
    receipt_a_id = _create_receipt_with_state(
        client_a,
        "Tenant A Private Corp",
        "5000.00",
        "2026-09-15",
        currency="USD",
        category_slug="software",
        status="approved",
    )

    # Tenant B creates a small approved receipt
    receipt_b_id = _create_receipt_with_state(
        client_b,
        "Tenant B Coffee Shop",
        "12.50",
        "2026-09-15",
        currency="USD",
        category_slug="meals",
        status="approved",
    )

    # Verify Tenant B analytics never include Tenant A's data
    ov_b = client_b.get("/api/v1/analytics/overview").json()
    assert ov_b["total_approved_expenses"] == "12.50"
    assert ov_b["approved_receipt_count"] == 1

    mer_b = client_b.get("/api/v1/analytics/top-merchants").json()
    merchant_names_b = [m["merchant_name"] for m in mer_b["items"]]
    assert "Tenant A Private Corp" not in merchant_names_b
    assert merchant_names_b == ["Tenant B Coffee Shop"]

    rec_b = client_b.get("/api/v1/analytics/recent-expenses").json()
    rec_ids_b = [r["receipt_id"] for r in rec_b["items"]]
    assert receipt_a_id not in rec_ids_b
    assert rec_ids_b == [receipt_b_id]

    # Verify Tenant B exports never include Tenant A's data
    csv_b = client_b.get("/api/v1/exports/receipts.csv").text
    assert "Tenant A Private Corp" not in csv_b
    assert receipt_a_id not in csv_b
    assert "Tenant B Coffee Shop" in csv_b

    json_b = client_b.get("/api/v1/exports/receipts.json").json()
    assert json_b["record_count"] == 1
    assert json_b["receipts"][0]["receipt_id"] == receipt_b_id

    sum_b = client_b.get("/api/v1/exports/summary.csv").text
    assert "5000.00" not in sum_b
    assert "12.50" in sum_b
