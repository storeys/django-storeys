import hashlib
import json
import os
import shutil
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from threading import Thread
from unittest import skipUnless
from unittest.mock import patch

from django.apps import apps
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase

from storeys.emit import render_modules

EXAMPLE = Path(__file__).parent / "client"


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class ClientSourceTests(SimpleTestCase):
    def test_missing_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesMessage(CommandError, "index.html"):
                call_command("export_storeys", client=Path(tmp) / "client", output=Path(tmp) / "out")


@skipUnless(os.environ.get("STOREYS_JS") and find_spec("playwright"),
            "Set STOREYS_JS and install the collect extra for Chromium boot tests.")
class ClientBootTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client_dir = shutil.copytree(EXAMPLE, Path(tmp.name) / "client")
        self.output = Path(tmp.name) / "out"

    def collect(self, **options):
        call_command("export_storeys", client=self.client_dir, output=self.output,
                     stdout=StringIO(), **options)

    def test_export_boots_from_static_output_alone(self):
        from playwright.sync_api import sync_playwright

        self.collect()
        manifest = json.loads((self.output / "manifest.json").read_text())
        self.assertEqual(manifest["shell"], "index.html")
        self.assertEqual(set(manifest["sha256"]), set(manifest["files"]) - {"manifest.json"})
        for path, digest in manifest["sha256"].items():
            self.assertEqual(hashlib.sha256((self.output / path).read_bytes()).hexdigest(), digest, path)

        # An ordinary static server, without the collector's request handler.
        handler = partial(StaticHandler, directory=str(self.output))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(executable_path=os.getenv("STOREYS_CHROMIUM"))
                page = browser.new_page()
                requests = []
                page.on("request", lambda request: requests.append(request.url))
                origin = f"http://127.0.0.1:{server.server_port}/"
                page.goto(origin)
                self.assertEqual(page.locator("main h1").inner_text(timeout=5000), "Welcome")
                self.assertTrue(all(url.startswith(origin) for url in requests))
                for path in ("loader.js", "receipts/urls.js", "notes/urls.js", "app/templates/app/base.html"):
                    self.assertIn(origin + path, requests)
                browser.close()
            finally:
                server.shutdown()
                thread.join()

    def test_stale_output_cannot_hide_missing_startup_import(self):
        self.collect()
        previous = (self.output / "manifest.json").read_bytes()
        (self.client_dir / "loader.js").unlink()
        (self.client_dir / "main.js").write_text("import './loader.js';")
        with self.assertRaisesMessage(CommandError, "loader.js"):
            self.collect()
        self.assertEqual((self.output / "manifest.json").read_bytes(), previous)
        self.assertEqual((self.output / "main.js").read_bytes(), (EXAMPLE / "main.js").read_bytes())

    def test_missing_lazy_urlconf(self):
        def incomplete(project):
            modules = render_modules(project)
            del modules["receipts/urls.js"]
            return modules

        with patch("storeys.collect.render_modules", incomplete):
            with self.assertRaisesMessage(CommandError, "receipts/urls.js"):
                self.collect()
        self.assertFalse((self.output / "manifest.json").exists())

    def test_required_nested_template(self):
        app = apps.get_app_config("app")
        copy = shutil.copytree(app.path, self.client_dir.parent / "app")
        base = copy / "templates/app/base.html"
        base.write_text('{% include "app/required.html" %}' + base.read_text())
        with patch.object(app, "path", str(copy)):
            with self.assertRaisesMessage(CommandError, "app/required.html"):
                self.collect()
        self.assertFalse((self.output / "manifest.json").exists())

    def test_precompiled_boot_and_unowned_output(self):
        self.output.mkdir()
        kept = self.output / "main.js"
        kept.write_text("hand-written")
        with self.assertRaisesMessage(CommandError, "main.js"):
            self.collect(precompile=True)
        self.assertEqual(kept.read_text(), "hand-written")
        self.assertFalse((self.output / "manifest.json").exists())

    def test_template_loader_can_probe_another_app(self):
        # The loader misses app/templates/notes/note.html before finding
        # notes/templates/notes/note.html. Comments and raw text are inert.
        app = apps.get_app_config("app")
        copy = shutil.copytree(app.path, self.client_dir.parent / "app")
        (copy / "templates/app/index.html").write_text(
            '{# {% extends "missing-parent.html" %} #}'
            '{% raw %}{% include "missing.html" %}{% endraw %}'
            '{% include "notes/note.html" %}'
        )
        with patch.object(app, "path", str(copy)):
            self.collect()

    def test_missing_import_map_binding(self):
        shell = self.client_dir / "index.html"
        shell.write_text(shell.read_text().replace('"storeys":', '"other":'))
        with self.assertRaisesMessage(CommandError, 'module specifier "storeys"'):
            self.collect()
        self.assertFalse((self.output / "manifest.json").exists())
