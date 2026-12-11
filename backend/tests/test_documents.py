import pytest
from rest_framework.test import APIClient
from test_delivery import setup_delivery
from orders.services import record_verified_event
from finance.pdf import pdf_document

def test_order_documents(setup_delivery):
    users,campus,point,order=setup_delivery
    c=APIClient()
    base=f"/api/v1/orders/{order.pk}/documents/"
    c.force_authenticate(users["outsider"])
    assert c.get(base+"summary.pdf").status_code==404
    c.force_authenticate(users["customer"])
    assert c.get(base+"receipt.pdf").status_code==409
    invoice=c.get(base+"invoice.pdf")
    assert invoice.status_code==200 and invoice.content.startswith(b"%PDF-")
    assert invoice["Cache-Control"]=="private, no-store"
    record_verified_event(order.payment.reference,"pdf-payment",10000,"NGN")
    receipt=c.get(base+"receipt.pdf")
    assert receipt.status_code==200
    assert receipt.content.startswith(b"%PDF-")
    assert receipt["Content-Type"]=="application/pdf"
    assert "NST-RCP-" in receipt["Content-Disposition"]
    assert c.get(f"/api/v1/orders/{order.pk}/verify-receipt/").json()["verified"] is True
    assert c.get(base+"invoice.pdf").status_code==409
    c.force_authenticate(users["outsider"])
    assert c.get(f"/api/v1/orders/{order.pk}/verify-receipt/").status_code==404

def test_financial_reports_scope(setup_delivery):
    users,campus,point,order=setup_delivery
    c=APIClient()
    c.force_authenticate(users["outsider"])
    base=f"/api/v1/campuses/{campus.slug}/"
    assert c.get(base+"earnings/report.pdf").status_code==403
    assert c.get(base+"reconciliation/report.pdf").status_code==403
    c.force_authenticate(users["operations"])
    for url in (base+"earnings/report.pdf",base+"reconciliation/report.pdf","/api/v1/settlements/report.pdf"):
        response=c.get(url)
        assert response.status_code==200 and response.content.startswith(b"%PDF-")

def test_renderer_multiple_pages():
    response=pdf_document("Sample","NST-SAMPLE",[("Customer","A & B <example>")],["Description","Amount"],[["Long product name "*5,"NGN 1.00"] for _ in range(100)],("Total","NGN 100.00"))
    assert response.content.startswith(b"%PDF-")
    assert response.content.count(b"/Type /Page")>2
