"""Read ``settings.STOREYS``.

One dict, no second config file. Unknown keys are an error so a typo does
not silently export nothing.
"""

import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

_KEYS = {"APPS", "VIEWS", "OUTPUT", "HASHCONF", "IMPORT", "JS", "JS_VIEWS"}


class StoreysConfigError(ImproperlyConfigured):
    """``STOREYS`` is missing a value or has the wrong shape."""


def get_config():
    raw = getattr(settings, "STOREYS", {})
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise StoreysConfigError("STOREYS must be a dict.")
    unknown = sorted(set(raw) - _KEYS)
    if unknown:
        raise StoreysConfigError(f"Unknown STOREYS keys: {', '.join(unknown)}.")

    js = raw.get("JS", os.environ.get("STOREYS_JS") or None)
    if js is not None and not isinstance(js, (str, Path)):
        raise StoreysConfigError("STOREYS['JS'] must be a path.")

    return {
        "APPS": _strings(raw, "APPS"),
        "VIEWS": _strings(raw, "VIEWS"),
        "OUTPUT": _output(raw.get("OUTPUT")),
        "HASHCONF": _hashconf(raw.get("HASHCONF")),
        "IMPORT": _import_from(raw.get("IMPORT", "storeys")),
        "JS": None if js in (None, "") else Path(js),
        "JS_VIEWS": _js_views(raw.get("JS_VIEWS", {})),
    }


def _strings(raw, key):
    value = raw.get(key, [])
    if isinstance(value, tuple):
        value = list(value)
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise StoreysConfigError(f"STOREYS['{key}'] must be a list of non-empty strings.")
    return list(value)


def _hashconf(value):
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise StoreysConfigError("STOREYS['HASHCONF'] must be a URLconf module path.")
    return value


def _js_views(value):
    if value in (None, {}):
        return {}
    if not isinstance(value, dict):
        raise StoreysConfigError(
            "STOREYS['JS_VIEWS'] must map a dotted view path to a JavaScript module specifier."
        )
    cleaned = {}
    for key, spec in value.items():
        if not isinstance(key, str) or not key or not isinstance(spec, str) or not spec.strip():
            raise StoreysConfigError(
                "STOREYS['JS_VIEWS'] must map a dotted view path to a JavaScript module specifier."
            )
        cleaned[key] = spec
    return cleaned


def _import_from(value):
    if not isinstance(value, str) or not value.strip():
        raise StoreysConfigError("STOREYS['IMPORT'] must be a non-empty string.")
    return value


def _output(value):
    if value is None:
        base = getattr(settings, "BASE_DIR", None)
        if not base:
            raise StoreysConfigError("Set STOREYS['OUTPUT'] or BASE_DIR.")
        return Path(base) / "storeys_export"
    return Path(value)
