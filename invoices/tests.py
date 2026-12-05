from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .models import BusinessSettings, Invoice
from .utils import (
    amount_in_words_inr,
    calculate_invoice_totals,
    calculate_line_amount,
    calculate_line_details,
    format_inr,
)


class InvoiceUnitTests(TestCase):
    def test_line_details_and_qa_invoice_totals(self):
        item1 = calculate_line_details(10, 200, 10)
        self.assertEqual(item1["gross_amount"], Decimal("2000.00"))
        self.assertEqual(item1["discount_amount"], Decimal("200.00"))
        self.assertEqual(item1["net_amount"], Decimal("1800.00"))

        item2 = calculate_line_details(5, 100, 0)
        self.assertEqual(item2["gross_amount"], Decimal("500.00"))
        self.assertEqual(item2["discount_amount"], Decimal("0.00"))
        self.assertEqual(item2["net_amount"], Decimal("500.00"))

        totals = calculate_invoice_totals(
            items=[
                {"quantity": 10, "rate": 200, "discount_percent": 10, "unit": "PCS"},
                {"quantity": 5, "rate": 100, "discount_percent": 0, "unit": "PCS"},
            ],
            gst_enabled=False,
            gst_rate=18,
            previous_balance=500,
            amount_paid=1000,
        )
        self.assertEqual(totals["subtotal"], Decimal("2300.00"))
        self.assertEqual(totals["total_discount"], Decimal("200.00"))
        self.assertEqual(totals["grand_total"], Decimal("2300.00"))
        self.assertEqual(totals["current_balance"], Decimal("1800.00"))
        self.assertEqual(totals["compatible_unit"], "PCS")

        self.assertEqual(calculate_line_amount(72, 270, 0), Decimal("19440.00"))
        self.assertEqual(
            amount_in_words_inr(Decimal("19440.00")),
            "INR Nineteen Thousand Four Hundred Forty Only",
        )
        self.assertEqual(format_inr(Decimal("1234567.50")), "₹ 12,34,567.50")


class BillingFlowTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="admin_test",
            password="TestPassword#2026",
            is_staff=True,
        )

    def test_protected_routes_redirect_when_logged_out(self):
        res = self.client.get(reverse("invoices:dashboard"))
        self.assertEqual(res.status_code, 302)
        self.assertIn("/billing/login/", res["Location"])

    def test_create_invoice_no_dr_suffix_and_pdf_download(self):
        logged_in = self.client.login(
            username="admin_test", password="TestPassword#2026"
        )
        self.assertTrue(logged_in)

        res_create = self.client.post(
            reverse("invoices:create"),
            {
                "invoice_date": date(2026, 10, 22).isoformat(),
                "customer_name": "QA Test Party",
                "item_description[]": ["Item 1", "Item 2"],
                "item_work_description[]": ["Sliding frame installation", ""],
                "item_quantity[]": ["10", "5"],
                "item_unit[]": ["PCS", "PCS"],
                "item_rate[]": ["200", "100"],
                "item_per[]": ["PCS", "PCS"],
                "item_discount[]": ["10", "0"],
                "previous_balance": "500",
                "amount_paid": "1000",
            },
        )
        self.assertEqual(res_create.status_code, 302)
        inv = Invoice.objects.get()
        self.assertEqual(inv.invoice_number, "SE-2026-0001")
        self.assertEqual(inv.grand_total, Decimal("2300.00"))
        self.assertEqual(inv.current_balance, Decimal("1800.00"))

        # Detail page should include optional description of work and not contain Dr/Cr suffix
        res_detail = self.client.get(reverse("invoices:detail", args=[inv.pk]))
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, "Sliding frame installation")
        self.assertNotContains(res_detail, "1,800.00 Dr")

        # Download PDF
        res_pdf = self.client.get(reverse("invoices:pdf", args=[inv.pk]))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf["Content-Type"], "application/pdf")
        self.assertTrue(res_pdf.content.startswith(b"%PDF-"))
