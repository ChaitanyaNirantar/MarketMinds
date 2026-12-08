from django import template
from django.conf import settings

register = template.Library()


@register.simple_tag
def app_url():
    """The React app's address (PUBLIC_APP_URL), for "Open the app" links."""
    return settings.PUBLIC_APP_URL.rstrip("/")
