"""Django checks for ``STOREYS``."""

from importlib import import_module

from django.apps import apps
from django.core.checks import Error, Tags, Warning, register

from storeys.conf import StoreysConfigError, get_config


@register(Tags.urls)
def check_config(app_configs, **kwargs):
    if app_configs is not None and not any(config.name == "storeys" for config in app_configs):
        return []
    try:
        config = get_config()
    except StoreysConfigError as exc:
        return [Error(str(exc), id="storeys.E001")]
    installed = {config.label for config in apps.get_app_configs()}
    warnings = []
    for label in config["APPS"]:
        if label not in installed:
            warnings.append(
                Warning(
                    f"STOREYS['APPS'] lists {label!r}, which is not an installed app.",
                    id="storeys.W001",
                )
            )
    if config["HASHCONF"]:
        try:
            import_module(config["HASHCONF"])
        except ImportError:
            warnings.append(
                Warning(
                    f"STOREYS['HASHCONF'] {config['HASHCONF']!r} could not be imported.",
                    id="storeys.W002",
                )
            )
    return warnings
