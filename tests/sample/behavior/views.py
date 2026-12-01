from django import forms
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.http import HttpResponse
from django.views.generic import DetailView, FormView, ListView, RedirectView, TemplateView


class OnlyName(TemplateView):
    template_name = "behavior/plain.html"


class WithExtra(TemplateView):
    template_name = "behavior/plain.html"
    extra_context = {"heading": "Hi"}


class WithEngine(TemplateView):
    template_name = "behavior/plain.html"
    template_engine = "django"


class WithContentType(TemplateView):
    template_name = "behavior/plain.html"
    content_type = "text/plain"


class WithResponseClass(TemplateView):
    template_name = "behavior/plain.html"
    response_class = HttpResponse


class NarrowMethods(TemplateView):
    template_name = "behavior/plain.html"
    http_method_names = ["get", "head"]


def _handler(name):
    def method(self, *args, **kwargs):
        return None

    method.__name__ = name
    return method


_METHODS = (
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "trace",
    "dispatch",
    "http_method_not_allowed",
    "setup",
    "get_context_data",
    "get_template_names",
    "render_to_response",
)

OVERRIDES = {}
for _name in _METHODS:
    OVERRIDES[_name] = type(
        f"Overrides_{_name}",
        (TemplateView,),
        {"template_name": "behavior/plain.html", _name: _handler(_name)},
    )


class AddsContext:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["added"] = True
        return context


class ThroughMixin(AddsContext, TemplateView):
    template_name = "behavior/plain.html"


class Intermediate(TemplateView):
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class ThroughBase(Intermediate):
    template_name = "behavior/plain.html"


class JsOptIn(TemplateView):
    template_name = "behavior/plain.html"
    storeys_js = "./views.js"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Hi"
        return context


class JsOther(TemplateView):
    template_name = "behavior/plain.html"
    storeys_js = "./other.js"

    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class Mapped(TemplateView):
    template_name = "behavior/plain.html"

    def post(self, request, *args, **kwargs):
        return HttpResponse("posted")


class Go(RedirectView):
    pattern_name = "stock"


class GoQuery(RedirectView):
    pattern_name = "stock"
    query_string = True


class GoPreserve(RedirectView):
    pattern_name = "stock"
    preserve_request = True


class GoCustom(RedirectView):
    url = "/elsewhere/"

    def get_redirect_url(self, *args, **kwargs):
        return "/custom/"


class GoInterpolated(RedirectView):
    url = "/items/%(pk)s/"


class Listing(ListView):
    storeys_export = True
    template_name = "behavior/plain.html"


class Searching(FormView):
    storeys_export = True
    template_name = "behavior/plain.html"
    form_class = forms.Form


class One(DetailView):
    storeys_export = True
    template_name = "behavior/plain.html"


class Guarded(PermissionRequiredMixin, TemplateView):
    template_name = "behavior/plain.html"
    permission_required = "behavior.view"


class CustomLogin(LoginRequiredMixin, TemplateView):
    template_name = "behavior/plain.html"
    login_url = "/custom-login/"


class Raises(LoginRequiredMixin, TemplateView):
    template_name = "behavior/plain.html"
    raise_exception = True


class OtherNext(LoginRequiredMixin, TemplateView):
    template_name = "behavior/plain.html"
    redirect_field_name = "return"


def bare_func(request):
    return HttpResponse("no")


bare_func.storeys_export = True


def js_func(request):
    return HttpResponse("yes")


js_func.storeys_export = True
js_func.storeys_js = "./views.js"
