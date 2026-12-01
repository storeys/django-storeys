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
    "APPS": ["app", "receipts"],
    "VIEWS": [],
    "HASH_ROUTES": True,
}
```

`StoreysJinja2` is Django's Jinja2 backend with one change: it reads `<app>/templates/`, the directory storeys searches. Django's own Jinja2 backend reads `<app>/jinja2/`.

Templates are Jinja2, shared by both sides:

```jinja
<a href="{{ url('receipts:detail', pk=receipt.id) }}">{{ receipt.title }}</a>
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

A `TemplateView` becomes `TemplateView.asView({ templateName })`. `storeys_target` is copied to `target`. Any other view is referenced as `views.<ClassName>` from a `views.js` next to that module. django-storeys does not write `views.js`, and a later run will not delete it.

Routes in the project `ROOT_URLCONF` are not covered by `APPS`, because that module is not an installed app. Put page routes in an app URLconf, or list the view in `VIEWS`.

```bash
python manage.py export_storeys
python manage.py export_storeys --output ./storeys_export --precompile
```

The default output directory is `BASE_DIR/storeys_export`. The command writes:

| Path | What it is |
| --- | --- |
| `urls.js` and `<app>/urls.js` | ES modules. `include()` of a Python module is `() => import('./<app>/urls.js')`. |
| `<app>/templates/...` | The app's Jinja2 templates, laid out for storeys' app-directories loader. |
| `static/...` | Static files from those apps, via Django's app-directories finder. |
| `routing.js` | `export const hashRoutes`. |
| `manifest.json` | Routes, gaps, and the file list. The next run deletes files that disappeared from this list. |
| `compiled.js` | Only with `--precompile`. |

## Hash routes

`HASH_ROUTES` defaults to true. The 2016 project treated the hash fragment as meaningful, and that decision stands, so the export records it.

storeys vONE does not read the flag. `browser.js` resolves `location.pathname` and leaves `href="#..."` to the browser. `routing.js` is the seam: when the client grows a hash mode, it can branch on this export without a new Django setting.

## Offline

Offline desktop is not built here. The export directory is the packaged tree a later file app can point `readSource` at, and `compiled.js` is the precompiled map storeys already knows how to render without `new Function`. `--precompile` shells out to Node and nunjucks, the same call as `storeys/template/precompile.js`. It needs `STOREYS["JS"]` or `STOREYS_JS` pointing at a storeys checkout. There is no service worker, cache, or outbox.

## Tests

```bash
python -m django test tests --settings=tests.settings
```

Set `STOREYS_JS` to a storeys vONE checkout (`npm install` there first) to also render the sample pages in storeys and compare them with Django's Jinja2 backend. The workflow pins storeys commit `08e760f8bc8a474b1ee5c66ee1074b417e90df69`.

## License

BSD, copyright 2015 BeeDesk, Inc. See `LICENSE`. vONE did not relicense.
