from django.urls import path

from storeys.batch import BatchView
from tests.sample.api import views

app_name = "api"

urlpatterns = [
    path("batch/", BatchView.as_view(), name="batch"),
    path("receipts/", views.ReceiptList.as_view(), name="receipt-list"),
    path("receipts/<int:pk>/", views.ReceiptDetail.as_view(), name="receipt-detail"),
    path("lines/", views.LineList.as_view(), name="line-list"),
    path("lines/<int:pk>/", views.LineDetail.as_view(), name="line-detail"),
]
