import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase, override_settings
from django.urls import NoReverseMatch, Resolver404, resolve, reverse

from storeys.collect import write_export
from storeys.export import export_routes
from storeys.jinja2 import hashurl

RECEIPTS = [
    {"id": 1, "title": "Coffee", "amount": "4.50", "month": "2026-11"},
    {"id": 2, "title": "Paper", "amount": "12.00", "month": "2026-10"},
]
PAGES = [
    {"key": "/", "name": "app/index.html", "context": {}},
    {"key": "/receipts/", "name": "receipts/list.html", "context": {"receipts": RECEIPTS}},
    {"key": "/receipts/1/", "name": "receipts/detail.html", "context": {"receipt": RECEIPTS[0]}},
]
STOREYS_JS = os.environ.get("STOREYS_JS")
HERE = Path(__file__).resolve().parent


def norm(html):
    return re.sub(r"\s+", " ", html).strip()


def django_html(name, context):
    data = {"csrf_token": "tok123", **context}
    return norm(render_to_string(name, data))


class JinjaTests(SimpleTestCase):
    def test_url_static_and_csrf_match_django(self):
        self.assertEqual(reverse("home"), "/")
        self.assertEqual(reverse("receipts:detail", kwargs={"pk": 1}), "/receipts/1/")
        self.assertEqual(
            reverse("receipts:by-month", kwargs={"year": "2026", "month": "11"}),
            "/receipts/by-month/2026-11/",
        )
        home = django_html("app/index.html", {})
        self.assertIn('href="/"', home)
        self.assertIn('href="/receipts/"', home)
        self.assertIn('href="/static/app/app.css"', home)
        listed = django_html("receipts/list.html", {"receipts": RECEIPTS})
        self.assertIn('href="/receipts/1/"', listed)
        self.assertIn("Coffee", listed)
        self.assertIn('href="/receipts/by-month/2026-11/"', listed)
        detail = django_html("receipts/detail.html", {"receipt": RECEIPTS[0]})
        self.assertIn('value="tok123"', detail)
        self.assertIn('name="csrfmiddlewaretoken"', detail)
        self.assertIn('action="/receipts/1/"', detail)
        self.assertIn('href="#note/1/"', detail)
        self.assertIn('href="#tag/coffee/"', detail)
        self.assertIn('href="#legacy/2026/"', detail)

    def test_hashurl_matrix(self):
        self.assertEqual(hashurl("notes:note", pk=1), "#note/1/")
        self.assertEqual(hashurl("notes:tag", slug="coffee"), "#tag/coffee/")
        self.assertEqual(hashurl("notes:legacy", code="2026"), "#legacy/2026/")
        match = resolve("/note/1/", urlconf=settings.STOREYS["HASHCONF"])
        self.assertEqual(match.namespace, "notes")
        self.assertEqual(match.url_name, "note")
        self.assertEqual(match.kwargs["pk"], 1)
        with self.assertRaises(NoReverseMatch):
            hashurl("notes:missing")
        with self.assertRaises(Resolver404):
            resolve("/no/such/hash/", urlconf=settings.STOREYS["HASHCONF"])

    def test_csrf_attribute_escapes_like_storeys(self):
        html = django_html("receipts/detail.html", {"receipt": RECEIPTS[0], "csrf_token": 'a&b"c'})
        self.assertIn('value="a&amp;b&quot;c"', html)


@unittest.skipUnless(
    STOREYS_JS and (Path(STOREYS_JS) / "storeys" / "index.js").is_file(),
    "Set STOREYS_JS to a storeys vONE checkout to compare rendered HTML.",
)
class ParityTests(SimpleTestCase):
    def test_django_and_storeys_render_the_same_html(self):
        index = str(Path(STOREYS_JS) / "storeys" / "index.js")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            with override_settings(STOREYS={**_storeys(), "IMPORT": index, "JS": STOREYS_JS}):
                write_export(export_routes(), output, precompile=True)
            rendered = _storeys_render(index, output, compiled=False)
            compiled = _storeys_render(index, output, compiled=True)
        for page in PAGES:
            django = django_html(page["name"], page["context"])
            self.assertEqual(django, norm(rendered[page["key"]]), page["key"])
            self.assertEqual(django, norm(compiled[page["key"]]), page["key"] + " compiled")
        self.assertEqual(rendered["__unknownHash"], "Resolver404")
        self.assertEqual(compiled["__unknownHash"], "Resolver404")


def _storeys():
    return {
        "APPS": list(settings.STOREYS["APPS"]),
        "VIEWS": list(settings.STOREYS["VIEWS"]),
        "HASHCONF": settings.STOREYS["HASHCONF"],
    }


def _storeys_render(index, output, *, compiled):
    pages = Path(output) / "pages.json"
    pages.write_text(json.dumps(PAGES), encoding="utf-8")
    command = ["node", str(HERE / "render_parity.mjs"), index, str(output), str(pages)]
    if compiled:
        command.append("--compiled")
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout)


if __name__ == "__main__":
    unittest.main()
