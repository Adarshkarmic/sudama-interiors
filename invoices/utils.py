from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from fpdf import FPDF

FONT_DIR = Path(__file__).resolve().parent / "fonts"


def round2(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0.00")
    try:
        d = Decimal(str(value).strip())
        if not d.is_finite():
            return Decimal("0.00")
        return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0.00")


def calculate_line_details(quantity, rate, discount_percent=0) -> dict[str, Decimal]:
    q = max(Decimal("0.00"), round2(quantity))
    r = max(Decimal("0.00"), round2(rate))
    d = min(Decimal("100.00"), max(Decimal("0.00"), round2(discount_percent)))
    gross = round2(q * r)
    discount = round2(gross * (d / Decimal("100.00")))
    net = max(Decimal("0.00"), round2(gross - discount))
    return {
        "gross_amount": gross,
        "discount_amount": discount,
        "net_amount": net,
    }


def calculate_line_amount(quantity, rate, discount_percent=0) -> Decimal:
    return calculate_line_details(quantity, rate, discount_percent)["net_amount"]


def get_compatible_unit(items) -> str | None:
    units = []
    for item in items:
        u = item.unit if hasattr(item, "unit") else item.get("unit", "PCS")
        units.append((u or "PCS").strip().upper())
    if not units:
        return None
    first = units[0]
    return first if all(u == first for u in units) else None


def calculate_invoice_totals(
    *,
    items: list[dict],
    gst_enabled: bool = False,
    gst_rate=0,
    previous_balance=0,
    amount_paid=0,
) -> dict:
    total_qty = Decimal("0.00")
    total_discount = Decimal("0.00")
    subtotal = Decimal("0.00")

    for item in items:
        qty = max(Decimal("0.00"), round2(item.get("quantity", 0)))
        rate = max(Decimal("0.00"), round2(item.get("rate", 0)))
        disc = max(Decimal("0.00"), round2(item.get("discount_percent", 0)))
        total_qty = round2(total_qty + qty)
        line = calculate_line_details(qty, rate, disc)
        total_discount = round2(total_discount + line["discount_amount"])
        subtotal = round2(subtotal + line["net_amount"])

    taxable_amount = subtotal
    rate_pct = max(Decimal("0.00"), round2(gst_rate)) if gst_enabled else Decimal("0.00")
    gst_amount = (
        round2(subtotal * (rate_pct / Decimal("100.00")))
        if gst_enabled
        else Decimal("0.00")
    )
    grand_total = round2(subtotal + gst_amount)
    prev = round2(previous_balance)
    paid = max(Decimal("0.00"), round2(amount_paid))
    current_balance = round2(prev + grand_total - paid)

    return {
        "total_items": len(items),
        "total_quantity": total_qty,
        "compatible_unit": get_compatible_unit(items),
        "total_discount": total_discount,
        "subtotal": subtotal,
        "taxable_amount": taxable_amount,
        "gst_amount": gst_amount,
        "grand_total": grand_total,
        "current_balance": current_balance,
    }


def format_number_in(value) -> str:
    d = round2(value)
    sign = "-" if d < 0 else ""
    abs_val = abs(d)
    int_part, dec_part = f"{abs_val:.2f}".split(".")
    if len(int_part) <= 3:
        formatted = int_part
    else:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    return f"{sign}{formatted}.{dec_part}"


def format_inr(value) -> str:
    d = round2(value)
    if d < 0:
        return f"-₹ {format_number_in(abs(d))}"
    return f"₹ {format_number_in(d)}"


_ONES = [
    "",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
    "Thirteen",
    "Fourteen",
    "Fifteen",
    "Sixteen",
    "Seventeen",
    "Eighteen",
    "Nineteen",
]
_TENS = [
    "",
    "",
    "Twenty",
    "Thirty",
    "Forty",
    "Fifty",
    "Sixty",
    "Seventy",
    "Eighty",
    "Ninety",
]


def _two_digits(n: int) -> str:
    if n == 0:
        return ""
    if n < 20:
        return _ONES[n]
    ten, one = divmod(n, 10)
    return f"{_TENS[ten]} {_ONES[one]}".strip()


def _three_digits(n: int) -> str:
    if n == 0:
        return ""
    hundred, rest = divmod(n, 100)
    parts = []
    if hundred:
        parts.append(f"{_ONES[hundred]} Hundred")
    if rest:
        parts.append(_two_digits(rest))
    return " ".join(parts)


def amount_in_words_inr(amount) -> str:
    d = round2(amount)
    abs_d = abs(d)
    rupees = int(abs_d)
    paise = int(round((abs_d - rupees) * 100))

    if rupees == 0 and paise == 0:
        return "INR Zero Only"

    def convert_int(n: int) -> str:
        if n == 0:
            return ""
        parts = []
        crore, rem = divmod(n, 10000000)
        lakh, rem = divmod(rem, 100000)
        thousand, rem = divmod(rem, 1000)
        if crore:
            parts.append(f"{convert_int(crore)} Crore")
        if lakh:
            parts.append(f"{_two_digits(lakh)} Lakh")
        if thousand:
            parts.append(f"{_two_digits(thousand)} Thousand")
        if rem:
            parts.append(_three_digits(rem))
        return " ".join(parts).strip()

    rupee_words = convert_int(rupees) if rupees > 0 else "Zero"
    prefix = "INR Minus" if d < 0 else "INR"
    if paise > 0:
        return f"{prefix} {rupee_words} and {_two_digits(paise)} Paise Only"
    return f"{prefix} {rupee_words} Only"


def format_invoice_date(d) -> str:
    if not d:
        return ""
    return d.strftime("%d-%b-%y")


def generate_invoice_pdf(invoice) -> bytes:
    """
    Generate an A4 portrait black-and-white traditional Indian business invoice PDF
    for SUDAMA ENTERPRISES using fpdf2 with embedded Noto Sans TTF fonts.
    """
    # A4 portrait in mm: 210 x 297
    margin_x = 12.7
    margin_top = 12.7
    margin_bottom = 12.7
    content_w = 210.0 - margin_x * 2  # 184.6 mm

    col_w = [11.0, 75.6, 25.5, 22.0, 14.0, 13.5, 23.0]  # sum = 184.6 mm

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.set_margins(margin_x, margin_top, margin_x)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_text_color(0, 0, 0)
    pdf.set_line_width(0.25)

    pdf.add_font("Noto", "", str(FONT_DIR / "NotoSans_400Regular.ttf"))
    pdf.add_font("Noto", "B", str(FONT_DIR / "NotoSans_700Bold.ttf"))
    pdf.add_font("Noto", "I", str(FONT_DIR / "NotoSans_400Regular_Italic.ttf"))

    pdf.add_page()
    y = margin_top

    # Top row: Invoice No. (left) and Dated (right)
    pdf.set_xy(margin_x, y)
    pdf.set_font("Noto", "", 9.5)
    pdf.write(5, "Invoice No. ")
    pdf.set_font("Noto", "B", 9.5)
    pdf.write(5, invoice.invoice_number)

    date_str = format_invoice_date(invoice.invoice_date)
    pdf.set_font("Noto", "", 9.5)
    lbl_w = pdf.get_string_width("Dated  ")
    pdf.set_font("Noto", "B", 9.5)
    val_w = pdf.get_string_width(date_str)
    pdf.set_xy(210.0 - margin_x - lbl_w - val_w, y)
    pdf.set_font("Noto", "", 9.5)
    pdf.write(5, "Dated  ")
    pdf.set_font("Noto", "B", 9.5)
    pdf.write(5, date_str)

    if invoice.due_date:
        pdf.set_xy(margin_x, y + 4.5)
        pdf.set_font("Noto", "", 8)
        pdf.cell(content_w, 4, f"Due: {format_invoice_date(invoice.due_date)}", align="R")

    y += 8.0

    # Business Name Centered
    pdf.set_xy(margin_x, y)
    pdf.set_font("Noto", "B", 14)
    pdf.cell(content_w, 6.5, (invoice.business_name or "SUDAMA ENTERPRISES").upper(), align="C")
    y = pdf.get_y() + 6.5

    meta_parts = []
    if invoice.business_address:
        meta_parts.append(invoice.business_address.replace("\n", ", "))
    if invoice.business_phone:
        meta_parts.append(f"Ph: {invoice.business_phone}")
    if invoice.business_email:
        meta_parts.append(invoice.business_email)
    if invoice.business_gstin:
        meta_parts.append(f"GSTIN: {invoice.business_gstin}")

    if meta_parts:
        pdf.set_xy(margin_x, y)
        pdf.set_font("Noto", "", 8)
        pdf.multi_cell(content_w, 4, "  |  ".join(meta_parts), align="C")
        y = pdf.get_y() + 1.5
    else:
        y += 1.5

    # Party Block
    party_lbl_x = margin_x + 50
    party_val_x = party_lbl_x + 14
    party_val_w = content_w - (party_val_x - margin_x)

    pdf.set_xy(party_lbl_x, y)
    pdf.set_font("Noto", "", 9.5)
    pdf.cell(14, 5, "Party :")

    pdf.set_xy(party_val_x, y)
    pdf.set_font("Noto", "B", 9.5)
    pdf.multi_cell(party_val_w, 4.5, invoice.customer_name.upper())
    py = pdf.get_y()

    if invoice.customer_address:
        pdf.set_xy(party_val_x, py)
        pdf.set_font("Noto", "", 8.8)
        pdf.multi_cell(party_val_w, 4.2, invoice.customer_address.upper())
        py = pdf.get_y()

    if invoice.customer_city:
        pdf.set_xy(party_val_x, py)
        pdf.set_font("Noto", "U", 8.8)
        pdf.cell(party_val_w, 4.5, invoice.customer_city.upper())
        py += 4.5

    cust_extras = []
    if invoice.customer_phone:
        cust_extras.append(f"Ph: {invoice.customer_phone}")
    if invoice.customer_gstin:
        cust_extras.append(f"GSTIN: {invoice.customer_gstin}")
    if cust_extras:
        pdf.set_xy(party_val_x, py)
        pdf.set_font("Noto", "", 8)
        pdf.multi_cell(party_val_w, 4, "  |  ".join(cust_extras))
        py = pdf.get_y()

    y = max(y + 8, py + 3)

    # Column X positions
    col_x = [margin_x]
    for w in col_w:
        col_x.append(col_x[-1] + w)

    items = list(invoice.items.all())
    item_dicts = [
        {
            "quantity": it.quantity,
            "rate": it.rate,
            "discount_percent": it.discount_percent,
            "unit": it.unit,
        }
        for it in items
    ]
    totals = calculate_invoice_totals(
        items=item_dicts,
        gst_enabled=invoice.gst_enabled,
        gst_rate=invoice.gst_rate,
        previous_balance=invoice.previous_balance,
        amount_paid=invoice.amount_paid,
    )
    show_breakdown = invoice.gst_enabled or totals["total_discount"] > 0

    header_h = 9.0
    total_row_h = 7.5
    footer_h = (
        52.0
        + (7.0 if show_breakdown else 0.0)
        + (5.0 if invoice.amount_paid > 0 else 0.0)
        + (8.0 if (invoice.notes or invoice.bank_details) else 0.0)
    )
    max_table_bottom_last = 297.0 - margin_bottom - footer_h - total_row_h
    max_page_bottom = 297.0 - margin_bottom - 8.0

    def draw_table_header(top_y: float) -> float:
        pdf.rect(margin_x, top_y, content_w, header_h)
        for cx in col_x[1:-1]:
            pdf.line(cx, top_y, cx, top_y + header_h)

        pdf.set_font("Noto", "", 8.5)
        pdf.set_xy(col_x[0], top_y + 1.0)
        pdf.multi_cell(col_w[0], 3.5, "Sl\nNo.", align="C")

        headers = [
            (1, "Description of Goods"),
            (2, "Quantity"),
            (3, "Rate"),
            (4, "per"),
            (5, "Disc. %"),
            (6, "Amount"),
        ]
        for idx, text in headers:
            pdf.set_xy(col_x[idx], top_y + 2.2)
            pdf.cell(col_w[idx], 4.5, text, align="C")

        return top_y + header_h

    def draw_verticals(from_y: float, to_y: float):
        for cx in col_x:
            pdf.line(cx, from_y, cx, to_y)

    table_body_start = draw_table_header(y)
    cur_y = table_body_start + 1.5

    for idx, item in enumerate(items, start=1):
        pdf.set_font("Noto", "B", 8.8)
        lines = pdf.multi_cell(col_w[1] - 2, 4.2, item.description, dry_run=True, output="LINES")
        work_text = (getattr(item, "description_of_work", "") or "").strip()
        work_lines = []
        if work_text:
            pdf.set_font("Noto", "", 8.0)
            work_lines = pdf.multi_cell(
                col_w[1] - 2, 3.8, work_text, dry_run=True, output="LINES"
            )
        row_h = max(
            6.0,
            len(lines) * 4.2 + (len(work_lines) * 3.8 + 1.0 if work_lines else 0.0) + 2.0,
        )

        if cur_y + row_h > max_page_bottom:
            draw_verticals(table_body_start, max_page_bottom)
            pdf.line(margin_x, max_page_bottom, margin_x + content_w, max_page_bottom)
            pdf.add_page()
            table_body_start = draw_table_header(margin_top)
            cur_y = table_body_start + 1.5

        pdf.set_font("Noto", "", 8.8)
        pdf.set_xy(col_x[0], cur_y)
        pdf.cell(col_w[0], 4.5, str(idx), align="C")

        pdf.set_font("Noto", "B", 8.8)
        pdf.set_xy(col_x[1] + 1, cur_y)
        pdf.multi_cell(col_w[1] - 2, 4.2, item.description, align="L")
        if work_text:
            pdf.set_font("Noto", "", 8.0)
            pdf.set_xy(col_x[1] + 1, pdf.get_y() + 0.5)
            pdf.multi_cell(col_w[1] - 2, 3.8, work_text, align="L")

        pdf.set_xy(col_x[2], cur_y)
        pdf.cell(
            col_w[2] - 1,
            4.5,
            f"{format_number_in(item.quantity)} {item.unit}",
            align="R",
        )

        pdf.set_font("Noto", "", 8.8)
        pdf.set_xy(col_x[3], cur_y)
        pdf.cell(col_w[3] - 1, 4.5, format_number_in(item.rate), align="R")

        pdf.set_xy(col_x[4], cur_y)
        pdf.cell(col_w[4], 4.5, item.per or item.unit, align="C")

        if item.discount_percent > 0:
            pdf.set_xy(col_x[5], cur_y)
            pdf.cell(
                col_w[5] - 1,
                4.5,
                f"{format_number_in(item.discount_percent)}%",
                align="R",
            )

        pdf.set_font("Noto", "B", 8.8)
        pdf.set_xy(col_x[6], cur_y)
        pdf.cell(col_w[6] - 1, 4.5, format_number_in(item.amount), align="R")

        cur_y += row_h

    if cur_y > max_table_bottom_last:
        draw_verticals(table_body_start, cur_y + 2)
        pdf.line(margin_x, cur_y + 2, margin_x + content_w, cur_y + 2)
        pdf.add_page()
        table_body_start = draw_table_header(margin_top)
        cur_y = table_body_start + 4

    table_bottom = max(cur_y + 2, max_table_bottom_last)
    draw_verticals(table_body_start, table_bottom)

    # Total Row
    pdf.rect(margin_x, table_bottom, content_w, total_row_h)
    for cx in col_x[1:-1]:
        pdf.line(cx, table_bottom, cx, table_bottom + total_row_h)

    tot_y = table_bottom + 1.5
    pdf.set_font("Noto", "", 9)
    pdf.set_xy(col_x[1], tot_y)
    pdf.cell(col_w[1] - 1.5, 4.5, "Total", align="R")

    compatible_unit = get_compatible_unit(items)
    pdf.set_font("Noto", "B", 9)
    pdf.set_xy(col_x[2], tot_y)
    pdf.cell(
        col_w[2] - 1,
        4.5,
        f"{format_number_in(invoice.total_quantity)} {compatible_unit}"
        if compatible_unit
        else "—",
        align="R",
    )

    pdf.set_xy(col_x[5], tot_y)
    pdf.cell(col_w[5] + col_w[6] - 1, 4.5, format_inr(invoice.grand_total), align="R")

    # Footer
    fy = table_bottom + total_row_h + 2.5

    if invoice.gst_enabled:
        pdf.set_xy(margin_x, fy)
        pdf.set_font("Noto", "", 8.2)
        pdf.cell(
            content_w,
            4.5,
            f"Subtotal: {format_inr(invoice.subtotal)}  |  "
            f"GST ({format_number_in(invoice.gst_rate)}%): {format_inr(invoice.gst_amount)}  |  "
            f"Grand Total: {format_inr(invoice.grand_total)}",
            align="R",
        )
        fy += 5.5

    pdf.set_xy(margin_x, fy)
    pdf.set_font("Noto", "", 8.2)
    pdf.cell(90, 4, "Amount Chargeable (in words)")
    pdf.set_xy(margin_x, fy)
    pdf.set_font("Noto", "I", 8.2)
    pdf.cell(content_w, 4, "E. & O.E", align="R")

    words_y = fy + 4.5
    pdf.set_xy(margin_x, words_y)
    pdf.set_font("Noto", "B", 9)
    pdf.multi_cell(95, 4.2, amount_in_words_inr(invoice.grand_total))

    bal_x = margin_x + 104
    bal_w = content_w - 104
    bal_y = words_y

    pdf.set_xy(bal_x, bal_y)
    pdf.set_font("Noto", "", 8.8)
    pdf.cell(35, 4.5, "Previous Balance:")
    if invoice.previous_balance != 0:
        pdf.cell(bal_w - 35, 4.5, format_inr(invoice.previous_balance), align="R")
    bal_y += 4.8

    if invoice.amount_paid > 0:
        pdf.set_xy(bal_x, bal_y)
        pdf.cell(35, 4.5, "Amount Paid:")
        pdf.cell(bal_w - 35, 4.5, format_inr(invoice.amount_paid), align="R")
        bal_y += 4.8

    pdf.set_xy(bal_x, bal_y)
    pdf.cell(35, 4.5, "Current Balance :")
    pdf.set_font("Noto", "B", 9)
    pdf.cell(
        bal_w - 35,
        4.5,
        format_inr(invoice.current_balance),
        align="R",
    )

    decl_y = max(words_y + 12, bal_y + 7.5)
    pdf.set_xy(margin_x, decl_y)
    pdf.set_font("Noto", "U", 8.2)
    pdf.cell(90, 4, "Declaration")

    pdf.set_xy(margin_x, decl_y + 4.2)
    pdf.set_font("Noto", "", 8)
    decl_text = (
        invoice.declaration
        or "We declare that this invoice shows the actual price of the goods described and that all particulars are true and correct."
    )
    pdf.multi_cell(90, 3.8, decl_text)
    left_bottom = pdf.get_y()

    if invoice.bank_details:
        pdf.set_xy(margin_x, left_bottom + 1)
        pdf.set_font("Noto", "", 7.5)
        pdf.multi_cell(90, 3.5, f"Bank: {invoice.bank_details}")
        left_bottom = pdf.get_y()

    if invoice.notes:
        pdf.set_xy(margin_x, left_bottom + 1)
        pdf.set_font("Noto", "I", 7.5)
        pdf.multi_cell(90, 3.5, f"Note: {invoice.notes}")
        left_bottom = pdf.get_y()

    pdf.set_xy(margin_x, decl_y)
    pdf.set_font("Noto", "B", 9)
    pdf.cell(
        content_w,
        4.5,
        f"for {(invoice.business_name or 'SUDAMA ENTERPRISES').upper()}",
        align="R",
    )

    pdf.set_xy(margin_x, decl_y + 13.5)
    pdf.set_font("Noto", "", 8.2)
    pdf.cell(
        content_w,
        4.5,
        invoice.authorised_signatory or "Authorised Signatory",
        align="R",
    )

    comp_y = max(left_bottom + 3, decl_y + 20)
    pdf.set_xy(margin_x, comp_y)
    pdf.set_font("Noto", "U", 8.2)
    pdf.cell(content_w, 4.5, "This is a Computer Generated Invoice", align="C")

    return bytes(pdf.output())
