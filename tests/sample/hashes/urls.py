from django.urls import include, path

urlpatterns = [
    path("", include("tests.sample.notes.urls")),
]
