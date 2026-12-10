from django.urls import path
from django.views.generic import TemplateView

from tests.sample.behavior.views import Go, JsOptIn, JsOther, OnlyName, js_func

urlpatterns = [
    path("stock/", TemplateView.as_view(template_name="behavior/plain.html"), name="stock"),
    path("named/", OnlyName.as_view(), name="named"),
    path("go/", Go.as_view(), name="go"),
    path("js/", JsOptIn.as_view(), name="js"),
    path("other/", JsOther.as_view(), name="other"),
    path("func/", js_func, name="func"),
]
