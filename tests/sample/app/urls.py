from django.urls import include, path, re_path
from django.views.generic import TemplateView

from tests.sample.app.views import Go, Home, Legacy

urlpatterns = [
    path("", Home.as_view(), name="home"),
    path("go/", Go.as_view(), name="go"),
    re_path(r"^legacy/(?P<code>[0-9]{4})/$", Legacy.as_view(), name="legacy"),
    path("plain/", TemplateView.as_view(template_name="app/index.html")),
    path(
        "inline/",
        include(
            (
                [
                    path("", Home.as_view(), name="inside"),
                ],
                "inline",
            )
        ),
    ),
]
