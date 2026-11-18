# Display formatting filters for the administrator pages.
from django import template

from admin.services.display_format import DisplayFormat

register = template.Library()


@register.filter
def seconds(milliseconds):
    """Format a duration in milliseconds as seconds with one decimal, such as 2.4 s."""
    return DisplayFormat.seconds(milliseconds)


@register.filter
def percent(value):
    """Format a percentage with at most one decimal, such as 96.5%."""
    return DisplayFormat.percent(value)
