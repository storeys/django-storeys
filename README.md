# django-storeys

django-storeys exports a Django URL conf, and the Jinja2 templates and static files behind it, for [storeys](https://github.com/storeys/storeys) vONE.

vONE is the browser library: `path()` / `re_path()` / `include()`, class-based views, and Jinja2 templates rendered by nunjucks. This package is the Django 6 side of that. One URLconf, written for Django, walked with Django's resolver, written out as the ES modules storeys imports.

```js
import { include, path } from 'storeys';

export default [
  path('', include(() => import('./app/urls.js'))),
  path('receipts/', include(() => import('./receipts/urls.js'), 'receipts')),
];
```

```js
export const appName = 'receipts';

export default [
  path('', list, 'list'),
  path('<int:pk>/', detail, 'detail'),
];
```

The client is untrusted. Exporting a route lets the browser reverse it and render a template. Django still decides every read and write.

This line is not published to PyPI.

## Install

Python 3.12+, Django 6.1.

```bash
pip install -e .
```

Add `storeys` to `INSTALLED_APPS` and point the Jinja2 backend at the same globals the browser uses:

```python
INSTALLED_APPS = [
    # ...
    "storeys",
    "app",
    "receipts",
]

TEMPLATES = [
    {
        "BACKEND": "storeys.jinja2.StoreysJinja2",
        "APP_DIRS": True,
        "OPTIONS": {"environment": "storeys.jinja2.environment"},
    }
]

STOREYS = {
    "APPS": ["app", "receipts", "notes"],
    "VIEWS": [],
    "HASHCONF": "notes.hashes",
}
```

`StoreysJinja2` is Django's Jinja2 backend with one change: it reads `<app>/templates/`, the directory storeys searches. Django's own Jinja2 backend reads `<app>/jinja2/`.

Templates are Jinja2, shared by both sides:

```jinja
<a href="{{ url('receipts:detail', pk=receipt.id) }}">{{ receipt.title }}</a>
<a href="{{ hashurl('notes:note', pk=receipt.id) }}">Note</a>
<link rel="stylesheet" href="{{ static('app/app.css') }}">
{{ csrf_input() }}
```

## Allow-list

`export_storeys` walks `get_resolver().url_patterns`. A named pattern is exported when:

- its URLconf belongs to an app in `STOREYS["APPS"]`, and the view is a `TemplateView` or `RedirectView` (or a subclass), or
- the view class or function is listed in `STOREYS["VIEWS"]` by dotted path, or
- the view sets `storeys_export = True`.

`storeys_export = False` keeps a view out even when its app is listed. Unnamed patterns are skipped. Anything else in an allow-listed app, including a function view, is skipped until it is named in `VIEWS` or marked `storeys_export`.

`LoginRequiredMixin` and `storeys_login_required = True` wrap the browser view in `loginRequired()`. That is a navigation hint. The server still checks.

A plain `TemplateView` becomes `TemplateView.asView({ templateName })`. `storeys_target` is copied to `target`. A plain `RedirectView` becomes `RedirectView.asView({ url, patternName, permanent })`. `LoginRequiredMixin` with Django's default login redirect becomes `loginRequired()`.

A subclass that replaces request or context behavior is refused. That includes `get`, `post`, `dispatch`, `get_context_data`, `get_template_names`, `render_to_response`, `get_redirect_url`, and the same methods inherited from a mixin or an intermediate base, plus `extra_context`, `content_type`, `query_string`, `preserve_request`, and URL `kwargs` defaults. The error names the view and the method or attribute. Opt in by setting `storeys_js` to a module specifier, or `STOREYS["JS_VIEWS"]` to a map of dotted path to specifier. The export then imports that module and uses its export of the same name. django-storeys does not write the module, and a later run will not delete it.

```python
class ReceiptList(TemplateView):
    template_name = "receipts/list.html"
    storeys_js = "./views.js"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["receipts"] = self.get_queryset()
        return context
```

```js
import * as views from './views.js';

export default [
  path('', views.ReceiptList, 'list'),
];
```

Routes in the project `ROOT_URLCONF` are not covered by `APPS`, because that module is not an installed app. Put page routes in an app URLconf, or list the view in `VIEWS`.

```bash
python manage.py export_storeys
python manage.py export_storeys --output ./storeys_export --precompile
```

The default output directory is `BASE_DIR/storeys_export`. The command writes:

| Path | What it is |
| --- | --- |
| `urls.js` and `<app>/urls.js` | Path ES modules. `include()` of a Python module is `() => import('./<app>/urls.js')`. |
| `hashes.js` | `ROOT_HASHCONF`, same module shape, when `STOREYS["HASHCONF"]` is set. |
| `<app>/templates/...` | The app's Jinja2 templates, laid out for storeys' app-directories loader. |
| `static/...` | Static files from those apps, via Django's app-directories finder. |
| `manifest.json` | Routes, the `registerCache` list, SHA-256 hashes and the file list. The next run deletes files that disappeared from this list. |
| `compiled.js` | Only with `--precompile`. |

## Collect a bootable client

Use `export_storeys --client DIR` at build time to include a public client
directory and verify the first render in Chromium. Without `--client`, the
existing route and asset export still runs without a browser.

Try the example from this checkout with Node 22 and Python 3.12+:

```bash
python -m pip install -e '.[collect]'
python -m playwright install chromium
git clone https://github.com/storeys/storeys.git .storeys
git -C .storeys checkout 866accd62b9c4c9e64a2213314d2db5e1c674394
npm --prefix .storeys install --ignore-scripts
export STOREYS_JS="$PWD/.storeys"
python -m django export_storeys --settings=tests.settings --client tests/client --output storeys_export
python -m http.server 8765 --bind 127.0.0.1 --directory storeys_export
```

Open `http://127.0.0.1:8765/`. The page changes from “Loading…” to “Welcome”
with only the export directory served. Set `STOREYS_CHROMIUM` to an installed
Chromium executable instead of downloading one. Add `--precompile` to use
`compiled.js` in the example.

For your own project, point `--client` at a **public assets only** directory
separate from the output. Use [tests/client](tests/client) as a starting point.

- Provide `index.html` with the import map and module entry. All non-hidden
  files are copied relative to this directory, including any custom view
  modules. Symlinks and collisions with generated files are rejected.
- Set `STOREYS["JS"]` or `STOREYS_JS` to a Storeys checkout with npm dependencies
  installed. Collection ships its JS modules under `vendor/storeys/`, plus
  `vendor/nunjucks.min.js` and `vendor/nunjucks-esm.js`.
- Await `Storeys.start()` to load the generated URLconfs, including lazy
  includes. After the first successful render, signal
  `window.dispatchEvent(new Event('storeys:ready'))`. Propagate startup errors.
  The example uses the manifest's app order and optional hash URLconf.

Collection runs trusted client code in a fresh Chromium context. Only GETs
for staged files can succeed. Use local startup data if the first page normally
requires a live API. Missing scripts, failed imports, uncaught page errors and
a missing ready signal fail the command. The ready wait is ten seconds.
Storeys and Nunjucks resolve the actual templates, so a failed app-directory
probe can still fall through to the next app. The check covers the startup
path through the ready event. It cannot verify later interactions or branches
that did not run.

Validation runs in a clean staging directory. A failed boot leaves the previous
export intact. Deploy the output only after the command succeeds. The manifest
lists the shell under `shell` for a checked client and maps each exported path
to its SHA-256 hex digest under `sha256`, excluding the manifest itself.
At runtime serve the shell and assets directly, or check for the collected
manifest before serving the shell. No Django source scan or browser process
is needed at request time.

To reproduce the isolated boot and missing-file checks, run
`python -m django test tests.test_client --settings=tests.settings` with the
same environment.

## Hash routes

`STOREYS["HASHCONF"]` names a Django URLconf. It is walked with the same allow-list as the path conf and written as `hashes.js`, which the page loads as `ROOT_HASHCONF`. `include()`, `appName`, converters, and `re_path()` are the same as on the path side. A fragment `TemplateView` has to set `storeys_target`; storeys swaps that element and leaves the rest of the page. A hash that matches nothing stays an in-page anchor.

`hashurl()` reverses a name in that conf to `#note/1/`.

```js
import hashes from './hashes.js';

configure({
  ROOT_URLCONF: urlpatterns,
  ROOT_HASHCONF: hashes,
});
```

## Offline

The export directory is the shell a page can precache. `manifest.registerCache` lists every `.html`, `.js`, `.mjs`, and `.css` file in that tree — the suffixes `storeys/offline/worker.js` treats as cache-first. The page resolves them and passes them to `registerCache`:

```js
const manifest = await fetch(new URL('./manifest.json', exportBase)).then((res) => res.json());
await registerCache({
  script: new URL('./sw.js', exportBase).href,
  identity: user.id,
  urls: manifest.registerCache.map((path) => new URL(path, exportBase).href),
});
```

`--precompile` adds `compiled.js` to that list. It shells out to Node and nunjucks, the same call as `storeys/template/precompile.js`, and needs `STOREYS["JS"]` or `STOREYS_JS` pointing at a storeys checkout. `registerCache` requires an `identity` (a user id, or an explicit logged-out id such as `'anonymous'`). This package does not register the worker, choose that id, or queue writes. `OfflineData` and `WriteQueue` stay in the client. A `RequestError` from building a request is not queued; only a `NetworkError` from `fetch` is.

## Online batch

Mount `storeys.batch.BatchView` and list the routes one Save may call:

```python
path("api/batch/", BatchView.as_view()),

STOREYS = {
    "BATCH_ROUTES": [
        {"name": "api:receipt-detail", "methods": ["PATCH", "DELETE"]},
        {"name": "api:line-detail", "methods": ["PATCH", "DELETE"]},
        {"name": "api:line-list", "methods": ["POST"]},
    ],
}
```

`POST` a JSON array of `{method, url, data}`. Dispatch runs in order inside one `transaction.atomic()`. Only those local routes and methods are resolved. External URLs, another batch, and unlisted targets are rejected. Each operation calls the real view as the caller. A returned 4xx rolls the transaction back. Success returns ordered `results` with index, status, and data.

Use unique, fully qualified URL names and synchronous Django or DRF views
returning JSON or 204. Use the default database for every write and schedule
irreversible effects with `transaction.on_commit()`. A failed response identifies
the operation by index. Earlier results retain their view status with
`rolled_back: true` and null data. Redirects also reject the batch.

Keep Django CSRF middleware enabled on the batch endpoint. The inner requests
carry the caller's headers, session and user. View permissions, authentication
and validation run for each operation. Middleware runs only on the outer POST,
so exclude routes relying on path-specific middleware, response cookies, or
streaming. Offline replay stays separate.

From the Django checkout with dependencies installed, use Node 20+ and a
sibling dataset.js checkout. The seed command resets the disposable demo data.

```bash
git clone https://github.com/storeys/dataset.js.git ../dataset.js
git -C ../dataset.js checkout 7683e29a24ddf895f09aaf90802aa7ae93805a91
python -m django migrate --settings=tests.live_settings
python -m tests.seed_api
python -m django runserver 127.0.0.1:8766 --settings=tests.live_settings
# In another terminal, from the same Django checkout
DJANGO_ORIGIN=http://127.0.0.1:8766 node tests/client_batch.mjs
```

Set `DATASET_JS` to use a different checkout path. Reseed before each run.

## Tests

```bash
python -m django test tests --settings=tests.settings
```

Set `STOREYS_JS` to a storeys vONE checkout (`npm install` there first) to also render the sample pages in storeys and compare them with Django's Jinja2 backend, including `hashurl()` and an unknown fragment. The workflow pins storeys commit `866accd62b9c4c9e64a2213314d2db5e1c674394`.

## License

BSD, copyright 2015 BeeDesk, Inc. See `LICENSE`. vONE did not relicense.
