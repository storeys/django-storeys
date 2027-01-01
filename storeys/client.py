"""Build-time boot check. Only files in this export can answer browser requests."""

import os
from urllib.parse import unquote, urlsplit

from storeys.export import ExportError

_ORIGIN = "https://storeys.invalid"


def check_boot(root, manifest):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise ExportError("Install django-storeys[collect] and run playwright install chromium.") from exc

    files = set(manifest["files"])
    errors = []
    misses = []

    def serve(route):
        request = route.request
        url = urlsplit(request.url)
        path = unquote(url.path.removeprefix("/"))
        if f"{url.scheme}://{url.netloc}" != _ORIGIN or request.method != "GET":
            errors.append(f"Not a collected GET: {request.url}")
            route.abort()
        elif path in files:
            route.fulfill(path=root / path)
        else:
            # AppDirsLoader probes each installed app in order. A fetch miss
            # is only fatal if the loader ultimately fails to render.
            if request.resource_type in ("script", "document", "stylesheet"):
                errors.append(f"Missing {request.resource_type}: {path}")
            else:
                misses.append(path)
            route.fulfill(status=404, body="Not found")

    shell = manifest["shell"]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("STOREYS_CHROMIUM"))
            context = browser.new_context(service_workers="block")
            context.route("**/*", serve)
            context.route_web_socket("**/*", lambda socket: socket.close())
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.add_init_script("""
                addEventListener('error', () => window.__storeysBootFailed = true, true);
                addEventListener('unhandledrejection', () => window.__storeysBootFailed = true);
                addEventListener('storeys:ready', () => window.__storeysBootReady = true);
            """)
            page.set_default_timeout(10000)
            page.goto(f"{_ORIGIN}/{shell}", wait_until="domcontentloaded")
            if not errors:
                page.wait_for_function("window.__storeysBootReady || window.__storeysBootFailed")
                if not errors and not page.evaluate("Boolean(window.__storeysBootReady)"):
                    errors.append("Startup failed before storeys:ready")
            browser.close()
    except Error as exc:
        errors.append(str(exc))
    if errors:
        detail = "; ".join(errors)
        if misses:
            detail += "; missing paths: " + ", ".join(misses)
        raise ExportError(f"{shell} did not boot (expected storeys:ready): {detail}")
