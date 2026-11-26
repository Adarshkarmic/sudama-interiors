from django.contrib import admin
from .models import BusinessSettings, Invoice, InvoiceItem


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(admin.ModelAdmin):
    list_display = ("business_name", "invoice_prefix", "next_sequence", "updated_at")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number",
        "invoice_date",
        "customer_name",
        "grand_total",
        "current_balance",
    )
    search_fields = ("invoice_number", "customer_name")
    inlines = [InvoiceItemInline]
