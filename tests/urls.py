from django.urls import include, path

urlpatterns = [
    path("", include("tests.sample.app.urls")),
    path("receipts/", include("tests.sample.receipts.urls")),
    path("hidden/", include("tests.sample.hidden.urls")),
]
