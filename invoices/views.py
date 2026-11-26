from datetime import date
from decimal import Decimal
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import BusinessSettings, Invoice
from .utils import generate_invoice_pdf, round2


def staff_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_staff:
            return redirect(f"/billing/login/?next={request.path}")
        return view_func(request, *args, **kwargs)

    return _wrapped


def _ensure_env_admin():
    import os
    from django.contrib.auth import get_user_model

    env_user = (os.environ.get("DJANGO_ADMIN_USER") or "").strip()
    env_pass = os.environ.get("DJANGO_ADMIN_PASSWORD") or ""
    if not env_user or not env_pass:
        return
    User = get_user_model()
    user, created = User.objects.get_or_create(
        username=env_user,
        defaults={"is_staff": True, "is_superuser": True},
    )
    if created:
        user.set_password(env_pass)
        user.save()
    elif not user.is_staff:
        user.is_staff = True
        user.is_superuser = True
        user.save(update_fields=["is_staff", "is_superuser"])


def billing_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("invoices:dashboard")

    error = None
    if request.method == "POST":
        _ensure_env_admin()
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and next_url.startswith("/billing"):
                return redirect(next_url)
            return redirect("invoices:dashboard")
        error = "Invalid administrator credentials or insufficient permissions."

    return render(
        request,
        "invoices/login.html",
        {"error": error, "next": request.GET.get("next", "")},
    )


@require_POST
def billing_logout(request):
    logout(request)
    return redirect("invoices:login")


@staff_required
def dashboard(request):
    all_invoices = Invoice.objects.all()
    total_invoices = all_invoices.count()
    total_invoiced = (
        all_invoices.aggregate(total=Sum("grand_total"))["total"]
        or Decimal("0.00")
    )
    outstanding_balance = (
        all_invoices.filter(current_balance__gt=0).aggregate(
            total=Sum("current_balance")
        )["total"]
        or Decimal("0.00")
    )
    recent_invoices = all_invoices[:6]

    return render(
        request,
        "invoices/dashboard.html",
        {
            "total_invoices": total_invoices,
            "total_invoiced": total_invoiced,
            "outstanding_balance": outstanding_balance,
            "recent_invoices": recent_invoices,
        },
    )


@staff_required
def create_invoice(request):
    biz = BusinessSettings.get_solo()
    next_number = biz.preview_next_number()
    error = None

    if request.method == "POST":
        customer_name = (request.POST.get("customer_name") or "").strip()
        invoice_date_str = (request.POST.get("invoice_date") or "").strip()
        due_date_str = (request.POST.get("due_date") or "").strip()

        descriptions = request.POST.getlist("item_description[]")
        quantities = request.POST.getlist("item_quantity[]")
        units = request.POST.getlist("item_unit[]")
        rates = request.POST.getlist("item_rate[]")
        pers = request.POST.getlist("item_per[]")
        discounts = request.POST.getlist("item_discount[]")

        items_data = []
        for i in range(len(descriptions)):
            desc = descriptions[i].strip()
            if not desc:
                continue
            try:
                qty = round2(quantities[i] if i < len(quantities) else 0)
                rate = round2(rates[i] if i < len(rates) else 0)
                disc = round2(discounts[i] if i < len(discounts) and discounts[i] else 0)
            except Exception:
                qty, rate, disc = Decimal("0.00"), Decimal("0.00"), Decimal("0.00")

            if qty <= 0:
                error = f"Item #{len(items_data) + 1}: Quantity must be greater than 0."
                break
            if rate < 0:
                error = f"Item #{len(items_data) + 1}: Rate must be 0 or greater."
                break
            if disc < 0 or disc > 100:
                error = f"Item #{len(items_data) + 1}: Discount % must be between 0 and 100."
                break

            unit = (units[i] if i < len(units) else "PCS").strip().upper() or "PCS"
            per = (pers[i] if i < len(pers) else unit).strip().upper() or unit
            items_data.append(
                {
                    "description": desc,
                    "quantity": qty,
                    "unit": unit,
                    "rate": rate,
                    "per": per,
                    "discount_percent": disc,
                }
            )

        if not error:
            if not customer_name:
                error = "Customer / Party Name is required."
            elif not items_data:
                error = "Please add at least one item with a description."

        if not error:
            try:
                inv_date = date.fromisoformat(invoice_date_str)
            except ValueError:
                inv_date = timezone.localdate()

            due_dt = None
            if due_date_str:
                try:
                    due_dt = date.fromisoformat(due_date_str)
                except ValueError:
                    due_dt = None

            gst_enabled = request.POST.get("gst_enabled") == "on"
            gst_rate = round2(request.POST.get("gst_rate") or 0) if gst_enabled else Decimal("0.00")
            prev_bal = round2(request.POST.get("previous_balance") or 0)
            amt_paid = max(Decimal("0.00"), round2(request.POST.get("amount_paid") or 0))

            invoice = Invoice.create_atomic(
                invoice_date=inv_date,
                due_date=due_dt,
                customer_name=customer_name,
                customer_address=request.POST.get("customer_address") or "",
                customer_city=request.POST.get("customer_city") or "",
                customer_phone=request.POST.get("customer_phone") or "",
                customer_gstin=request.POST.get("customer_gstin") or "",
                items_data=items_data,
                gst_enabled=gst_enabled,
                gst_rate=gst_rate,
                previous_balance=prev_bal,
                amount_paid=amt_paid,
                declaration=request.POST.get("declaration") or "",
                authorised_signatory=request.POST.get("authorised_signatory") or "",
                notes=request.POST.get("notes") or "",
                created_by=request.user,
            )
            messages.success(
                request, f"Invoice {invoice.invoice_number} saved successfully."
            )
            return redirect("invoices:detail", pk=invoice.pk)

    return render(
        request,
        "invoices/create.html",
        {
            "biz": biz,
            "next_number": next_number,
            "today": timezone.localdate().isoformat(),
            "error": error,
        },
    )


@staff_required
def invoice_list(request):
    q = (request.GET.get("q") or "").strip()
    date_from = (request.GET.get("date_from") or "").strip()
    date_to = (request.GET.get("date_to") or "").strip()

    qs = Invoice.objects.all()
    if q:
        qs = qs.filter(
            Q(invoice_number__icontains=q) | Q(customer_name__icontains=q)
        )
    if date_from:
        qs = qs.filter(invoice_date__gte=date_from)
    if date_to:
        qs = qs.filter(invoice_date__lte=date_to)

    return render(
        request,
        "invoices/list.html",
        {
            "invoices": qs,
            "q": q,
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@staff_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice.objects.prefetch_related("items"), pk=pk)
    return render(
        request,
        "invoices/detail.html",
        {
            "invoice": invoice,
            "auto_print": request.GET.get("print") == "1",
        },
    )


@staff_required
def invoice_pdf(request, pk):
    invoice = get_object_or_404(Invoice.objects.prefetch_related("items"), pk=pk)
    pdf_bytes = generate_invoice_pdf(invoice)
    safe_name = "".join(
        c if c.isalnum() or c in ("-", "_") else "_" for c in invoice.invoice_number
    )
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    disposition = "inline" if request.GET.get("inline") == "1" else "attachment"
    response["Content-Disposition"] = f'{disposition}; filename="{safe_name}.pdf"'
    response["Cache-Control"] = "no-store"
    return response


@staff_required
def business_settings(request):
    biz = BusinessSettings.get_solo()

    if request.method == "POST":
        biz.business_name = (
            request.POST.get("business_name") or "SUDAMA ENTERPRISES"
        ).strip()
        biz.address = (request.POST.get("address") or "").strip()
        biz.phone = (request.POST.get("phone") or "").strip()
        biz.whatsapp = (request.POST.get("whatsapp") or "").strip()
        biz.email = (request.POST.get("email") or "").strip()
        biz.gstin = (request.POST.get("gstin") or "").strip().upper()
        biz.logo_url = (request.POST.get("logo_url") or "").strip()
        biz.invoice_prefix = (request.POST.get("invoice_prefix") or "SE-2026-").strip()
        try:
            biz.next_sequence = max(1, int(request.POST.get("next_sequence") or 1))
        except ValueError:
            biz.next_sequence = 1
        biz.default_declaration = (request.POST.get("default_declaration") or "").strip()
        biz.authorised_signatory = (
            request.POST.get("authorised_signatory") or "Authorised Signatory"
        ).strip()
        biz.bank_details = (request.POST.get("bank_details") or "").strip()
        biz.save()
        messages.success(
            request,
            "Business settings saved. Future invoices will use these details.",
        )
        return redirect("invoices:settings")

    return render(request, "invoices/settings.html", {"biz": biz})
