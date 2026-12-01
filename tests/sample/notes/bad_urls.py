from django.urls import path

from tests.sample.notes.views import Bare

urlpatterns = [
    path("bare/", Bare.as_view(), name="bare"),
]
