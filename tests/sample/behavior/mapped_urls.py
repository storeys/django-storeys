from django.urls import path

from tests.sample.behavior.views import Mapped

urlpatterns = [
    path("mapped/", Mapped.as_view(), name="mapped"),
]
