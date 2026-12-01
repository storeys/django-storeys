from django.urls import path, re_path, register_converter

from tests.sample.receipts.converters import YearConverter
from tests.sample.receipts.views import ReceiptDetail, ReceiptList, Secret, api_receipts

try:
    register_converter(YearConverter, "yyyy")
except ValueError:
    pass

app_name = "receipts"

urlpatterns = [
    path("", ReceiptList.as_view(), name="list"),
    path("<int:pk>/", ReceiptDetail.as_view(), name="detail"),
    path("<slug:slug>/", ReceiptList.as_view(), name="by-slug"),
    re_path(
        r"^by-month/(?P<year>[0-9]{4})-(?P<month>[0-9]{2})/$",
        ReceiptList.as_view(),
        name="by-month",
    ),
    path("custom/<yyyy:year>/", ReceiptList.as_view(), name="by-year"),
    path("secret/", Secret.as_view(), name="secret"),
    path("api/", api_receipts, name="api"),
]
