"""Walk Django's live resolver and keep the routes a browser may run.

The 2016 exporter parsed ``urls.py`` with the ``ast`` module, looking for
``patterns()`` and ``url()``. Those calls are gone. This walks
``get_resolver().url_patterns`` instead, which is the tree Django itself
serves, and drops anything the allow-list does not name.
"""

import inspect
import re
from dataclasses import dataclass, field

from django.apps import apps
from django.urls import get_resolver
from django.urls.resolvers import LocalePrefixPattern, RegexPattern, RoutePattern, URLPattern, URLResolver
from django.utils.module_loading import import_string
from django.views.generic import RedirectView, TemplateView

from storeys.conf import get_config

_BUILTIN_CONVERTERS = {"int", "str", "slug", "uuid", "path"}
_PARAM = re.compile(r"<(?:(?P<converter>[^>:]+):)?(?P<parameter>[^>]+)>")
_JS_IDENT = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
_RESERVED = {
    "appName",
    "const",
    "default",
    "export",
    "function",
    "import",
    "include",
    "let",
    "loginRequired",
    "path",
    "re_path",
    "RedirectView",
    "return",
    "TemplateView",
    "var",
    "views",
}


class ExportError(Exception):
    """The URL conf can't be represented as a storeys module."""


@dataclass
class ViewSpec:
    style: str
    login_required: bool
    const: str | None = None
    template_name: str | None = None
    target: str | None = None
    redirect_url: str | None = None
    pattern_name: str | None = None
    permanent: bool = False
    export_name: str | None = None
    copies_query: bool = False


@dataclass
class Pattern:
    kind: str
    route: str
    name: str
    view: ViewSpec


@dataclass
class Module:
    key: str
    path: str
    app_name: str | None
    is_root: bool = False
    entries: list = field(default_factory=list)
    idents: set = field(default_factory=set)
    view_exports: list = field(default_factory=list)
    filled: bool = False


@dataclass
class Include:
    kind: str
    route: str
    namespace: str | None
    module: Module | None = None
    inline: Module | None = None


@dataclass
class Project:
    root: Module
    modules: dict
    import_from: str
    app_labels: list
    notes: list
    gaps: list
    routes: list
    hash_root: Module | None
    labels: set = field(default_factory=set)


def export_routes(resolver=None, *, config=None):
    """Return the allow-listed route tree for ``resolver`` (the root URLconf)."""
    config = dict(config or get_config())
    config["_loaded_views"] = _load_views(config["VIEWS"])
    resolver = resolver or get_resolver()
    key = _module_name(resolver) or "<root>"
    root = Module(key=key, path="urls.js", app_name=_module_app_name(resolver), is_root=True)
    project = Project(
        root=root,
        modules={key: root},
        import_from=config["IMPORT"],
        app_labels=[],
        notes=[],
        gaps=[],
        routes=[],
        hash_root=None,
    )
    label = _app_label(key) if key != "<root>" else None
    _fill(resolver, root, project, config, (), label, set(), fragment=False)
    project.hash_root = _export_hash(project, config)
    if project.hash_root is not None:
        _require_fragment_targets(project.hash_root, project, ())
    project.app_labels = _ordered_labels(project, config)
    _reject_path_collisions(project)
    return project


def _export_hash(project, config):
    module_name = config["HASHCONF"]
    if not module_name:
        return None
    resolver = get_resolver(module_name)
    key = _module_name(resolver) or "<hash>"
    if key in project.modules:
        raise ExportError(f"STOREYS['HASHCONF'] {module_name} is already exported as a path URLconf.")
    module = Module(key=key, path="hashes.js", app_name=_module_app_name(resolver), is_root=True)
    project.modules[key] = module
    _fill(resolver, module, project, config, (), _app_label(key), set(), fragment=True)
    return module


def _require_fragment_targets(module, project, namespaces):
    """A hash view replaces only its target. Without one, storeys would replace the page."""
    if module is None:
        return
    for entry in module.entries:
        if isinstance(entry, Include):
            child_ns = (*namespaces, entry.namespace) if entry.namespace else namespaces
            _require_fragment_targets(entry.inline or entry.module, project, child_ns)
            continue
        full = ":".join((*namespaces, entry.name))
        view = entry.view
        if view.style == "redirect":
            raise ExportError(f"{full} is a hash route and cannot be a redirect.")
        if view.style == "template" and not view.target:
            raise ExportError(
                f"{full} is a hash fragment view and must set storeys_target so it does not replace the page."
            )
        if view.style == "module":
            note = f"{full} is a hash view; its JavaScript view must set target."
            if note not in project.notes:
                project.notes.append(note)


def _load_views(paths):
    loaded = set()
    for dotted in paths:
        try:
            loaded.add(import_string(dotted))
        except ImportError as exc:
            raise ExportError(f"STOREYS['VIEWS'] entry {dotted!r} could not be imported.") from exc
    return loaded


def _fill(resolver, module, project, config, namespaces, urlconf_label, stack, *, fragment):
    if module.key in stack:
        raise ExportError(f"{module.key} includes itself.")
    if module.filled:
        return
    module.filled = True
    stack.add(module.key)
    try:
        for entry in resolver.url_patterns:
            if isinstance(entry, URLResolver):
                _consume_include(entry, module, project, config, namespaces, urlconf_label, stack, fragment=fragment)
            elif isinstance(entry, URLPattern):
                _consume_pattern(entry, module, project, config, namespaces, urlconf_label, fragment=fragment)
            else:
                raise ExportError(f"Can't export URL entry type {type(entry).__name__}.")
    finally:
        stack.remove(module.key)


def _consume_include(entry, module, project, config, namespaces, urlconf_label, stack, *, fragment):
    if isinstance(entry.pattern, LocalePrefixPattern):
        raise ExportError("i18n_patterns can't be exported. storeys has no language prefix.")
    child_namespaces = (*namespaces, entry.namespace) if entry.namespace else namespaces
    child_key = _module_name(entry)
    child_label = _app_label(child_key) if child_key else None
    if child_label is None:
        child_label = urlconf_label
    if child_key is None:
        inline = Module(
            key=f"<inline:{id(entry)}>",
            path=module.path,
            app_name=entry.app_name,
            idents=module.idents,
            view_exports=module.view_exports,
        )
        _fill(entry, inline, project, config, child_namespaces, child_label, stack, fragment=fragment)
        if not inline.entries:
            return
        kind, route, custom = _pattern_source(entry.pattern)
        _note_custom(project, route, custom)
        module.entries.append(Include(kind=kind, route=route, namespace=entry.namespace, inline=inline))
        _note_include_defaults(project, entry, route)
        return
    if child_key in stack:
        raise ExportError(f"{child_key} includes itself.")
    if child_key not in project.modules:
        project.modules[child_key] = Module(
            key=child_key,
            path=_js_path(child_key),
            app_name=entry.app_name,
        )
    child = project.modules[child_key]
    _fill(entry, child, project, config, child_namespaces, child_label, stack, fragment=fragment)
    if not child.entries:
        project.modules.pop(child_key, None)
        return
    kind, route, custom = _pattern_source(entry.pattern)
    _note_custom(project, f"{entry.namespace or child_key}:{route}", custom)
    module.entries.append(Include(kind=kind, route=route, namespace=entry.namespace, module=child))
    _note_include_defaults(project, entry, route)


def _consume_pattern(entry, module, project, config, namespaces, urlconf_label, *, fragment):
    candidates = _candidates(entry.callback)
    described = str(entry.pattern)
    full = ":".join((*namespaces, entry.name)) if entry.name else ""
    if _denied(candidates):
        project.notes.append(f"skipped {full or described} (storeys_export is false)")
        return
    allowed = _explicit(candidates, config) or (
        bool(urlconf_label) and urlconf_label in config["APPS"] and _is_page_view(candidates)
    )
    if not allowed:
        if urlconf_label and urlconf_label in config["APPS"] and entry.name:
            project.notes.append(
                f"skipped {full}; allow-listed apps export TemplateView and RedirectView only"
            )
        return
    if not entry.name:
        project.notes.append(f"skipped unnamed pattern {described}")
        return
    kind, route, custom = _pattern_source(entry.pattern)
    view = _view_spec(entry, candidates, module)
    module.entries.append(Pattern(kind=kind, route=route, name=entry.name, view=view))
    if view.style == "module" and view.export_name not in module.view_exports:
        module.view_exports.append(view.export_name)
    if view.copies_query:
        project.gaps.append(f"{full} sets query_string; storeys RedirectView does not copy the query.")
    label = _owning_label(candidates)
    if label:
        project.labels.add(label)
    record = {
        "name": full,
        "kind": kind,
        "route": route,
        "module": module.path,
        "loginRequired": view.login_required,
        "hash": fragment,
    }
    if view.template_name:
        record["template"] = view.template_name
    if view.export_name:
        record["export"] = view.export_name
    project.routes.append(record)
    if custom:
        project.gaps.append(
            f"{full} uses converter {', '.join(custom)}; emitted as re_path, so captured values are strings."
        )
    if entry.default_args:
        project.gaps.append(
            f"{full} has URL defaults {sorted(entry.default_args)}; storeys does not apply them."
        )


def _view_spec(entry, candidates, module):
    view_class = next((obj for obj in candidates if inspect.isclass(obj)), None)
    login_required = _login_required(candidates)
    if view_class is not None and issubclass(view_class, RedirectView):
        return _redirect_spec(entry, candidates, view_class, module, login_required)
    if view_class is not None and issubclass(view_class, TemplateView):
        template_name = _template_name(candidates, view_class, entry.name)
        target = _option(candidates, view_class, "storeys_target")
        return ViewSpec(
            style="template",
            login_required=login_required,
            const=_ident(entry.name, module.idents),
            template_name=template_name,
            target=target or None,
        )
    export_name = _export_name(candidates, view_class, entry.name)
    const = _ident(entry.name, module.idents) if login_required else None
    return ViewSpec(
        style="module",
        login_required=login_required,
        const=const,
        export_name=export_name,
    )


def _redirect_spec(entry, candidates, view_class, module, login_required):
    url = _option(candidates, view_class, "url")
    pattern_name = _option(candidates, view_class, "pattern_name")
    permanent = bool(_option(candidates, view_class, "permanent") or False)
    query_string = bool(_option(candidates, view_class, "query_string") or False)
    if not url and not pattern_name:
        raise ExportError(f"{entry.name} is a RedirectView with no url or pattern_name.")
    return ViewSpec(
        style="redirect",
        login_required=login_required,
        const=_ident(entry.name, module.idents),
        redirect_url=url or None,
        pattern_name=pattern_name or None,
        permanent=permanent,
        copies_query=query_string,
    )


def _template_name(candidates, view_class, url_name):
    name = _option(candidates, view_class, "template_name")
    if isinstance(name, (list, tuple)):
        raise ExportError(f"{url_name} has several template names. storeys takes one string.")
    if not isinstance(name, str) or not name:
        raise ExportError(f"{url_name} is a TemplateView with no template_name.")
    return name


def _option(candidates, view_class, name):
    for obj in candidates:
        initkwargs = getattr(obj, "view_initkwargs", None)
        if isinstance(initkwargs, dict) and name in initkwargs:
            return initkwargs[name]
    if name in getattr(view_class, "__dict__", {}):
        return getattr(view_class, name)
    for cls in view_class.mro():
        if name in cls.__dict__:
            return cls.__dict__[name]
    return None


def _export_name(candidates, view_class, url_name):
    if view_class is not None:
        name = view_class.__name__
    else:
        function = _unwrapped_function(candidates)
        name = getattr(function, "__name__", "")
    if not _JS_IDENT.match(name or ""):
        raise ExportError(
            f"{url_name} needs a JavaScript export name, and {name!r} is not an identifier. "
            "Point STOREYS['VIEWS'] at a named function or class."
        )
    return name


def _unwrapped_function(candidates):
    for obj in reversed(candidates):
        if not inspect.isclass(obj):
            return obj
    return candidates[-1]


def _candidates(callback):
    found = []
    current = callback
    seen = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        func = getattr(current, "func", None)
        if func is not None and not inspect.isfunction(current) and not inspect.ismethod(current):
            current = func
            continue
        found.append(current)
        view_class = getattr(current, "view_class", None)
        if inspect.isclass(view_class):
            found.append(view_class)
        current = getattr(current, "__wrapped__", None)
    return found


def _denied(candidates):
    return any(getattr(obj, "storeys_export", None) is False for obj in candidates)


def _explicit(candidates, config):
    names = set(config["VIEWS"])
    loaded = config["_loaded_views"]
    for obj in candidates:
        if getattr(obj, "storeys_export", None) is True:
            return True
        if obj in loaded:
            return True
        module = getattr(obj, "__module__", None)
        qualname = getattr(obj, "__qualname__", None)
        name = getattr(obj, "__name__", None)
        if module and qualname and f"{module}.{qualname}" in names:
            return True
        if module and name and f"{module}.{name}" in names:
            return True
    return False


def _is_page_view(candidates):
    return any(
        inspect.isclass(obj) and issubclass(obj, (TemplateView, RedirectView)) for obj in candidates
    )


def _login_required(candidates):
    for obj in candidates:
        if getattr(obj, "storeys_login_required", False):
            return True
        if inspect.isclass(obj) and _uses_login_required_mixin(obj):
            return True
    return False


def _uses_login_required_mixin(cls):
    # Imported by name so loading this module does not pull in auth models
    # while Django is still populating INSTALLED_APPS.
    return any(
        item.__module__ == "django.contrib.auth.mixins" and item.__name__ == "LoginRequiredMixin"
        for item in cls.mro()
    )


def _owning_label(candidates):
    for obj in candidates:
        module = getattr(obj, "__module__", None)
        if not module or module.startswith("django."):
            continue
        label = _app_label(module)
        if label:
            return label
    return None


def _pattern_source(pattern):
    if isinstance(pattern, RoutePattern):
        route = str(pattern)
        custom = _custom_converters(route)
        if custom:
            return "re_path", _endpoint_regex(pattern), custom
        return "path", route, []
    if isinstance(pattern, RegexPattern):
        return "re_path", pattern.regex.pattern, []
    raise ExportError(
        f"Can't export URL pattern type {type(pattern).__name__}. storeys has path() and re_path()."
    )


def _custom_converters(route):
    found = []
    for match in _PARAM.finditer(route):
        name = match.group("converter") or "str"
        if name not in _BUILTIN_CONVERTERS:
            found.append(name)
    return found


def _endpoint_regex(pattern):
    # Django anchors path() with \\Z. storeys anchors re_path() with $.
    text = pattern.regex.pattern
    if text.endswith("\\Z"):
        return text[:-2] + "$"
    return text


def _note_custom(project, label, custom):
    if custom:
        project.gaps.append(
            f"{label} uses converter {', '.join(custom)}; emitted as re_path, so captured values are strings."
        )


def _note_include_defaults(project, entry, route):
    if entry.default_kwargs:
        project.gaps.append(
            f"include {route!r} has extra keyword arguments; storeys does not pass them."
        )


def _ident(name, used):
    cleaned = re.sub(r"[^A-Za-z0-9_$]", "_", name)
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    base = cleaned
    number = 2
    while cleaned in used or cleaned in _RESERVED:
        cleaned = f"{base}_{number}"
        number += 1
    used.add(cleaned)
    return cleaned


def _ordered_labels(project, config):
    wanted = set(config["APPS"]) | project.labels
    labels = []
    for app_config in apps.get_app_configs():
        if app_config.label in wanted and app_config.label not in labels:
            labels.append(app_config.label)
    missing = [label for label in config["APPS"] if label not in labels]
    for label in missing:
        project.notes.append(f"STOREYS['APPS'] lists {label!r}, which is not installed.")
    return labels


def _reject_path_collisions(project):
    seen = {}
    for module in project.modules.values():
        if not module.is_root and not module.entries:
            continue
        previous = seen.get(module.path)
        if previous is not None:
            raise ExportError(f"{module.key} and {previous} both write {module.path}.")
        seen[module.path] = module.key


def _module_name(resolver):
    urlconf = resolver.urlconf_name
    if isinstance(urlconf, str):
        return urlconf
    name = getattr(urlconf, "__name__", None)
    if isinstance(name, str):
        return name
    return None


def _module_app_name(resolver):
    urlconf = resolver.urlconf_module
    return getattr(urlconf, "app_name", None)


def _app_label(module_name):
    if not module_name:
        return None
    owner = None
    for app_config in apps.get_app_configs():
        if module_name == app_config.name or module_name.startswith(app_config.name + "."):
            if owner is None or len(app_config.name) > len(owner.name):
                owner = app_config
    return None if owner is None else owner.label


def _js_path(module_name):
    owner = None
    for app_config in apps.get_app_configs():
        if module_name == app_config.name or module_name.startswith(app_config.name + "."):
            if owner is None or len(app_config.name) > len(owner.name):
                owner = app_config
    if owner is None:
        parts = module_name.split(".")
        if parts and parts[-1] == "urls":
            parts = parts[:-1]
        return "urls.js" if not parts else "/".join(parts) + "/urls.js"
    rest = module_name[len(owner.name):].lstrip(".")
    if rest in ("", "urls"):
        return f"{owner.label}/urls.js"
    if rest.endswith(".urls"):
        rest = rest[: -len(".urls")]
    return f"{owner.label}/{rest.replace('.', '/')}/urls.js"
