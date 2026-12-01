from django.views.generic import RedirectView, TemplateView


class Home(TemplateView):
    template_name = "app/index.html"


class Legacy(TemplateView):
    template_name = "app/legacy.html"


class Go(RedirectView):
    pattern_name = "home"
