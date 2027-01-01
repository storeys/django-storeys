import os
import django

os.environ["DJANGO_SETTINGS_MODULE"] = "tests.live_settings"
django.setup()

from tests.sample.api.models import Line, Receipt

Receipt.objects.all().delete()
receipt = Receipt.objects.create(pk=1, title="Coffee", payee="Blue Bottle", amount="4.50", month="2026-11")
Line.objects.create(pk=11, receipt=receipt, account=45, amount="4.00")
Line.objects.create(pk=12, receipt=receipt, account=67, amount="0.50")
print(receipt.id)
