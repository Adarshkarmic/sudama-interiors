import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class BusinessSettings(models.Model):
    business_name = models.CharField(max_length=200, default="SUDAMA ENTERPRISES")
    address = models.TextField(blank=True, default="")
    phone = models.CharField(max_length=40, blank=True, default="")
    whatsapp = models.CharField(max_length=40, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    gstin = models.CharField(max_length=32, blank=True, default="")
    logo_url = models.URLField(blank=True, default="")
    invoice_prefix = models.CharField(max_length=30, default="SE-2026-")
    next_sequence = models.PositiveIntegerField(default=1)
    default_declaration = models.TextField(
        default=(
            "We declare that this invoice shows the actual price of the goods "
            "described and that all particulars are true and correct."
        )
    )
    authorised_signatory = models.CharField(
        max_length=120, default="Authorised Signatory"
    )
    bank_details = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Business Settings"
        verbose_name_plural = "Business Settings"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def preview_next_number(self) -> str:
        return f"{self.invoice_prefix}{self.next_sequence:04d}"

    def __str__(self) -> str:
        return self.business_name


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice_number = models.CharField(max_length=64, unique=True)
    invoice_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)

    # Snapshot of business details at invoice creation time
    business_name = models.CharField(max_length=200, default="SUDAMA ENTERPRISES")
    business_address = models.TextField(blank=True, default="")
    business_phone = models.CharField(max_length=40, blank=True, default="")
    business_whatsapp = models.CharField(max_length=40, blank=True, default="")
    business_email = models.CharField(max_length=254, blank=True, default="")
    business_gstin = models.CharField(max_length=32, blank=True, default="")
    business_logo_url = models.URLField(blank=True, default="")
    bank_details = models.TextField(blank=True, default="")

    # Customer details
    customer_name = models.CharField(max_length=200)
    customer_address = models.TextField(blank=True, default="")
    customer_city = models.CharField(max_length=120, blank=True, default="")
    customer_phone = models.CharField(max_length=40, blank=True, default="")
    customer_gstin = models.CharField(max_length=32, blank=True, default="")

    # Totals
    total_quantity = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    subtotal = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    gst_enabled = models.BooleanField(default=False)
    gst_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    gst_amount = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    grand_total = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    previous_balance = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    amount_paid = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    current_balance = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )

    # Additional info
    declaration = models.TextField(blank=True, default="")
    authorised_signatory = models.CharField(
        max_length=120, default="Authorised Signatory"
    )
    notes = models.TextField(blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_invoices",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-invoice_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.invoice_number} - {self.customer_name}"

    @classmethod
    def create_atomic(
        cls,
        *,
        invoice_date,
        due_date=None,
        customer_name: str,
        customer_address: str = "",
        customer_city: str = "",
        customer_phone: str = "",
        customer_gstin: str = "",
        items_data: list[dict],
        gst_enabled: bool = False,
        gst_rate: Decimal = Decimal("0.00"),
        previous_balance: Decimal = Decimal("0.00"),
        amount_paid: Decimal = Decimal("0.00"),
        declaration: str = "",
        authorised_signatory: str = "",
        notes: str = "",
        created_by=None,
    ):
        from .utils import calculate_invoice_totals, calculate_line_amount, round2

        with transaction.atomic():
            biz = BusinessSettings.objects.select_for_update().filter(pk=1).first()
            if biz is None:
                biz = BusinessSettings.objects.create(pk=1)

            seq = biz.next_sequence
            inv_number = f"{biz.invoice_prefix}{seq:04d}"
            while cls.objects.filter(invoice_number=inv_number).exists():
                seq += 1
                inv_number = f"{biz.invoice_prefix}{seq:04d}"

            biz.next_sequence = seq + 1
            biz.save(update_fields=["next_sequence", "updated_at"])

            totals = calculate_invoice_totals(
                items=items_data,
                gst_enabled=gst_enabled,
                gst_rate=gst_rate,
                previous_balance=previous_balance,
                amount_paid=amount_paid,
            )

            invoice = cls.objects.create(
                invoice_number=inv_number,
                invoice_date=invoice_date,
                due_date=due_date,
                business_name=biz.business_name or "SUDAMA ENTERPRISES",
                business_address=biz.address,
                business_phone=biz.phone,
                business_whatsapp=biz.whatsapp,
                business_email=biz.email,
                business_gstin=biz.gstin,
                business_logo_url=biz.logo_url,
                bank_details=biz.bank_details,
                customer_name=customer_name.strip(),
                customer_address=customer_address.strip(),
                customer_city=customer_city.strip(),
                customer_phone=customer_phone.strip(),
                customer_gstin=customer_gstin.strip().upper(),
                total_quantity=totals["total_quantity"],
                subtotal=totals["subtotal"],
                gst_enabled=gst_enabled,
                gst_rate=round2(gst_rate) if gst_enabled else Decimal("0.00"),
                gst_amount=totals["gst_amount"],
                grand_total=totals["grand_total"],
                previous_balance=round2(previous_balance),
                amount_paid=round2(amount_paid),
                current_balance=totals["current_balance"],
                declaration=declaration.strip() or biz.default_declaration,
                authorised_signatory=(
                    authorised_signatory.strip() or biz.authorised_signatory
                ),
                notes=notes.strip(),
                created_by=created_by,
            )

            item_objs = []
            for idx, item in enumerate(items_data, start=1):
                qty = round2(item["quantity"])
                rate = round2(item["rate"])
                disc = round2(item.get("discount_percent", Decimal("0.00")))
                unit = (item.get("unit") or "PCS").strip().upper()
                per = (item.get("per") or unit).strip().upper()
                amount = calculate_line_amount(qty, rate, disc)
                item_objs.append(
                    InvoiceItem(
                        invoice=invoice,
                        sort_order=idx,
                        description=item["description"].strip(),
                        description_of_work=(item.get("description_of_work") or "").strip(),
                        quantity=qty,
                        unit=unit,
                        rate=rate,
                        per=per,
                        discount_percent=disc,
                        amount=amount,
                    )
                )
            InvoiceItem.objects.bulk_create(item_objs)
            return invoice


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="items"
    )
    sort_order = models.PositiveIntegerField(default=1)
    description = models.TextField()
    description_of_work = models.TextField(blank=True, default="")
    quantity = models.DecimalField(max_digits=14, decimal_places=2)
    unit = models.CharField(max_length=20, default="PCS")
    rate = models.DecimalField(max_digits=14, decimal_places=2)
    per = models.CharField(max_length=20, default="PCS")
    discount_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return f"{self.description[:40]} ({self.amount})"
