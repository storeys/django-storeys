from django.apps import AppConfig

from storeys.checks import check_config


class StoreysConfig(AppConfig):
    name = "storeys"
    verbose_name = "django-storeys"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # ``check_config`` is registered by import. Keep the name alive here.
        self.checks = (check_config,)
