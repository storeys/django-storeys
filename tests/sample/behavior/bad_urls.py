from django.urls import include, path
from django.views.generic import TemplateView

from tests.sample.behavior.views import (
    OVERRIDES,
    CustomLogin,
    GoCustom,
    GoInterpolated,
    GoPreserve,
    GoQuery,
    Guarded,
    Listing,
    NarrowMethods,
    One,
    OtherNext,
    Raises,
    Searching,
    ThroughBase,
    ThroughMixin,
    WithContentType,
    WithEngine,
    WithExtra,
    WithResponseClass,
    bare_func,
)

urlpatterns = [
    path("extra/", WithExtra.as_view(), name="extra"),
    path(
        "init-extra/",
        TemplateView.as_view(template_name="behavior/plain.html", extra_context={"heading": "Hi"}),
        name="init-extra",
    ),
    path(
        "init-type/",
        TemplateView.as_view(template_name="behavior/plain.html", content_type="text/plain"),
        name="init-type",
    ),
    path("engine/", WithEngine.as_view(), name="engine"),
    path("content-type/", WithContentType.as_view(), name="content-type"),
    path("response-class/", WithResponseClass.as_view(), name="response-class"),
    path("methods/", NarrowMethods.as_view(), name="methods"),
    path("mixin/", ThroughMixin.as_view(), name="mixin"),
    path("base/", ThroughBase.as_view(), name="base"),
    path("query/", GoQuery.as_view(), name="query"),
    path("preserve/", GoPreserve.as_view(), name="preserve"),
    path("redirect/", GoCustom.as_view(), name="redirect"),
    path("interpolate/", GoInterpolated.as_view(), name="interpolate"),
    path("list/", Listing.as_view(), name="list"),
    path("form/", Searching.as_view(), name="form"),
    path("detail/", One.as_view(), name="detail"),
    path("guarded/", Guarded.as_view(), name="guarded"),
    path("login/", CustomLogin.as_view(), name="login"),
    path("raises/", Raises.as_view(), name="raises"),
    path("next/", OtherNext.as_view(), name="next"),
    path("func/", bare_func, name="func"),
    path(
        "paged/",
        TemplateView.as_view(template_name="behavior/plain.html"),
        kwargs={"page": "1"},
        name="paged",
    ),
    path(
        "prefixed/",
        include(
            (
                [
                    path("", TemplateView.as_view(template_name="behavior/plain.html"), name="inner"),
                ],
                "inner",
            )
        ),
        kwargs={"section": "news"},
    ),
]

for _method, _view in OVERRIDES.items():
    urlpatterns.append(path(f"override-{_method.replace('_', '-')}/", _view.as_view(), name=f"override-{_method}"))
