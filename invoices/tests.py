from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .models import BusinessSettings, Invoice
from .utils import amount_in_words_inr, calculate_line_amount, format_inr


class InvoiceUnitTests(TestCase):
    def test_line_amount_and_words(self):
        self.assertEqual(calculate_line_amount(72, 270, 0), Decimal("19440.00"))
        self.assertEqual(calculate_line_amount(5, 500, 10), Decimal("2250.00"))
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

    def test_create_invoice_and_pdf_download(self):
        logged_in = self.client.login(
            username="admin_test", password="TestPassword#2026"
        )
        self.assertTrue(logged_in)

        # Update business settings
        res_set = self.client.post(
            reverse("invoices:settings"),
            {
                "business_name": "SUDAMA ENTERPRISES",
                "address": "Darbhanga, Bihar",
                "phone": "9876543210",
                "invoice_prefix": "SE-2026-",
                "next_sequence": "1",
                "default_declaration": "We declare that this invoice shows the actual price.",
                "authorised_signatory": "Authorised Signatory",
            },
        )
        self.assertEqual(res_set.status_code, 302)
        self.assertEqual(BusinessSettings.get_solo().address, "Darbhanga, Bihar")

        # Create invoice
        res_create = self.client.post(
            reverse("invoices:create"),
            {
                "invoice_date": date(2026, 10, 22).isoformat(),
                "customer_name": "Principal MRM College",
                "customer_address": "Lalbagh",
                "customer_city": "Darbhanga",
                "item_description[]": ["2 TRACK SLIDING SILVER WINDOW"],
                "item_quantity[]": ["72"],
                "item_unit[]": ["SQF"],
                "item_rate[]": ["270"],
                "item_per[]": ["SQF"],
                "item_discount[]": ["0"],
                "previous_balance": "0",
                "amount_paid": "0",
            },
        )
        self.assertEqual(res_create.status_code, 302)
        inv = Invoice.objects.get()
        self.assertEqual(inv.invoice_number, "SE-2026-0001")
        self.assertEqual(inv.grand_total, Decimal("19440.00"))

        # Download PDF
        res_pdf = self.client.get(reverse("invoices:pdf", args=[inv.pk]))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf["Content-Type"], "application/pdf")
        self.assertTrue(res_pdf.content.startswith(b"%PDF-"))
