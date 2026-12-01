"""Jinja2 environment whose globals match storeys.

Templates call ``url()``, ``static()``, and ``csrf_input()`` with Jinja2
syntax. storeys renders those same calls with nunjucks. The HTML matches
when both sides are given the same token; see the parity test.
"""

from django.middleware.csrf import get_token
from django.template.backends.jinja2 import Jinja2
from django.templatetags.static import static
from django.urls import NoReverseMatch, reverse
from jinja2 import Environment, pass_context
from markupsafe import Markup

from storeys.conf import get_config


class StoreysJinja2(Jinja2):
    """Jinja2 backend that reads ``<app>/templates/``, which is where storeys looks.

    Django's stock Jinja2 backend reads ``<app>/jinja2/``. storeys follows
    Django's app-directories layout (``templates``), so a shared template
    tree has to be found there.
    """

    app_dirname = "templates"


def environment(**options):
    env = Environment(**options)
    env.globals.update(
        {
            "url": url,
            "hashurl": hashurl,
            "static": static_url,
            "csrf_input": csrf_input,
            "None": None,
            "True": True,
            "False": False,
        }
    )
    env.tests["none"] = _is_none
    return env


def url(viewname, *args, **kwargs):
    return reverse(viewname, args=args, kwargs=kwargs)


def hashurl(viewname, *args, **kwargs):
    """Reverse a ``ROOT_HASHCONF`` name to ``#note/1/``, the form storeys uses."""
    module = get_config()["HASHCONF"]
    if not module:
        raise NoReverseMatch("hashurl() needs STOREYS['HASHCONF'].")
    path = reverse(viewname, urlconf=module, args=args, kwargs=kwargs)
    return "#" + path.lstrip("/")


def static_url(path):
    return static(path)


@pass_context
def csrf_input(context):
    token = context.get("csrf_token")
    if token is None or token == "NOTPROVIDED":
        request = context.get("request")
        token = get_token(request) if request is not None else ""
    safe = _escape_attr(str(token))
    return Markup(f'<input type="hidden" name="csrfmiddlewaretoken" value="{safe}">')


def _is_none(value):
    return value is None


def _escape_attr(value):
    # Same four characters storeys escapes. A shared template then matches.
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
