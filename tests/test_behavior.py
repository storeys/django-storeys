from django.test import SimpleTestCase, override_settings

from storeys.emit import render_modules
from storeys.export import ExportError, export_routes
from tests.sample.behavior.views import OVERRIDES

_METHODS = tuple(OVERRIDES)


def _settings(**extra):
    settings = {
        "APPS": ["behavior"],
        "VIEWS": [],
        "HASHCONF": None,
        "JS_VIEWS": {},
    }
    settings.update(extra)
    return settings


class PlainExportTests(SimpleTestCase):
    def test_template_name_redirect_and_js_opt_in(self):
        with override_settings(ROOT_URLCONF="tests.sample.behavior.ok_urls", STOREYS=_settings()):
            source = render_modules(export_routes())["urls.js"]
        self.assertIn("const stock = TemplateView.asView({ templateName: 'behavior/plain.html' });", source)
        self.assertIn("const named = TemplateView.asView({ templateName: 'behavior/plain.html' });", source)
        self.assertIn("const go = RedirectView.asView({ patternName: 'stock' });", source)
        self.assertIn("import * as views from './views.js';", source)
        self.assertIn("import * as views_2 from './other.js';", source)
        self.assertIn("path('js/', views.JsOptIn, 'js')", source)
        self.assertIn("path('other/', views_2.JsOther, 'other')", source)
        self.assertIn("path('func/', views.js_func, 'func')", source)
        self.assertNotIn("get_context_data", source)

    def test_js_views_setting_maps_a_dotted_path(self):
        mapped = {"tests.sample.behavior.views.Mapped": "./mapped.js"}
        with override_settings(
            ROOT_URLCONF="tests.sample.behavior.mapped_urls",
            STOREYS=_settings(JS_VIEWS=mapped),
        ):
            source = render_modules(export_routes())["urls.js"]
        self.assertIn("import * as views from './mapped.js';", source)
        self.assertIn("path('mapped/', views.Mapped, 'mapped')", source)
        self.assertNotIn("TemplateView.asView", source)


class DroppedBehaviorTests(SimpleTestCase):
    def test_every_override_is_named(self):
        with override_settings(ROOT_URLCONF="tests.sample.behavior.bad_urls", STOREYS=_settings()):
            with self.assertRaises(ExportError) as caught:
                export_routes()
        message = str(caught.exception)
        for method in _METHODS:
            self.assertIn(f"override-{method}", message)
            self.assertIn(method, message)
        for name, detail in (
            ("extra", "extra_context"),
            ("init-extra", "extra_context"),
            ("init-type", "content_type"),
            ("engine", "template_engine"),
            ("content-type", "content_type"),
            ("response-class", "response_class"),
            ("methods", "http_method_names"),
            ("mixin", "get_context_data"),
            ("base", "get ("),
            ("query", "query_string"),
            ("preserve", "preserve_request"),
            ("redirect", "get_redirect_url"),
            ("interpolate", "url ("),
            ("list", "get_context_data"),
            ("form", "post"),
            ("detail", "get_context_data"),
            ("guarded", "dispatch"),
            ("login", "login_url"),
            ("raises", "raise_exception"),
            ("next", "redirect_field_name"),
            ("func", "not a plain TemplateView or RedirectView"),
            ("paged", "URL defaults"),
            ("prefixed/", "URL defaults"),
        ):
            self.assertIn(name, message)
            self.assertIn(detail, message)
        self.assertIn("storeys_js", message)
        self.assertIn("JS_VIEWS", message)

    def test_mapped_view_without_the_setting_is_refused(self):
        with override_settings(ROOT_URLCONF="tests.sample.behavior.mapped_urls", STOREYS=_settings()):
            with self.assertRaises(ExportError) as caught:
                export_routes()
        self.assertIn("mapped", str(caught.exception))
        self.assertIn("post", str(caught.exception))
