from django import template
from invoices.utils import (
    amount_in_words_inr,
    format_inr,
    format_invoice_date,
    format_number_in,
)

register = template.Library()


@register.filter
def inr(value):
    return format_inr(value)


@register.filter
def num_in(value):
    return format_number_in(value)


@register.filter
def inr_words(value):
    return amount_in_words_inr(value)


@register.filter
def inv_date(value):
    return format_invoice_date(value)


@register.filter
def abs_val(value):
    try:
        return abs(value)
    except TypeError:
        return value
