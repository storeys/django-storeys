"""Write the export tree: URL modules, templates, static files, a manifest.

Files listed in a previous manifest and absent from this run are removed.
Anything else in the output directory, including a hand-written ``views.js``,
is left alone.
"""

import json
import os
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.staticfiles.finders import get_finder
from django.contrib.staticfiles.utils import get_files

from storeys.conf import get_config
from storeys.emit import render_modules
from storeys.export import ExportError
from storeys.offline import precompile_module
from storeys.version import __version__


def write_export(project, output, *, precompile=False):
    """Write ``project`` under ``output`` and return the manifest."""
    output = _check_output(Path(output))
    output.mkdir(parents=True, exist_ok=True)
    previous = _previous_files(output / "manifest.json")
    written = []
    notes = list(project.notes)
    for relative, source in render_modules(project).items():
        _write(output / relative, source, output, written)
    _copy_templates(output, project.app_labels, written)
    _copy_static(output, project.app_labels, written, notes)
    precompiled = False
    if precompile:
        js = get_config()["JS"]
        if js is None:
            raise ExportError("Set STOREYS['JS'] or the STOREYS_JS environment variable to precompile templates.")
        sources = _template_sources(output, project.app_labels)
        _write(output / "compiled.js", precompile_module(sources, storeys_js=js), output, written)
        precompiled = True
    views = _view_modules(project)
    for item in views:
        notes.append(f"{item['module']} must export {', '.join(item['exports'])}.")
    register_cache = _register_cache(written)
    written.append("manifest.json")
    manifest = {
        "generator": "django-storeys",
        "version": __version__,
        "hashConf": None if project.hash_root is None else project.hash_root.path,
        "import": project.import_from,
        "apps": list(project.app_labels),
        "routes": project.routes,
        "notes": notes,
        "gaps": list(project.gaps),
        "views": views,
        "precompiled": precompiled,
        "registerCache": register_cache,
        "routeCount": len(project.routes),
        "files": sorted(set(written)),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    _delete_stale(output, previous, manifest["files"])
    return manifest


_SHELL_SUFFIXES = {".html", ".js", ".mjs", ".css"}


def _register_cache(written):
    """Paths the storeys service worker can precache. Same suffixes as worker.js."""
    return sorted(path for path in written if Path(path).suffix in _SHELL_SUFFIXES)


def _view_modules(project):
    found = []
    for module in project.modules.values():
        if module.key.startswith("<inline:") or not module.view_exports:
            continue
        parent = Path(module.path).parent
        relative = "views.js" if str(parent) == "." else f"{parent.as_posix()}/views.js"
        found.append({"module": relative, "exports": list(module.view_exports)})
    return found


def _copy_templates(output, labels, written):
    for label in labels:
        source = Path(apps.get_app_config(label).path) / "templates"
        if source.is_dir():
            _copy_tree(source, output / label / "templates", output, written)


def _copy_static(output, labels, written, notes):
    if not apps.is_installed("django.contrib.staticfiles"):
        notes.append("django.contrib.staticfiles is not installed; static files were not copied.")
        return
    finder = get_finder("django.contrib.staticfiles.finders.AppDirectoriesFinder")
    wanted = set(labels)
    for app_config in apps.get_app_configs():
        if app_config.label not in wanted:
            continue
        storage = finder.storages.get(app_config.name)
        if storage is None or not storage.exists(""):
            continue
        # First installed app wins, same as Django's staticfiles finders.
        for relative in get_files(storage):
            dest = Path("static") / Path(relative)
            if dest.as_posix() in written:
                continue
            _copy_file(Path(storage.path(relative)), output / dest, output, written)


def _copy_tree(source, dest, output, written):
    for dirpath, dirnames, filenames in os.walk(source):
        dirnames[:] = [name for name in dirnames if name != "__pycache__"]
        for filename in filenames:
            if filename.endswith(".pyc"):
                continue
            full = Path(dirpath) / filename
            _copy_file(full, dest / full.relative_to(source), output, written)


def _template_sources(output, labels):
    # First installed app wins, matching Django and storeys.
    found = {}
    for label in labels:
        root = output / label / "templates"
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.is_file() and not path.name.endswith(".pyc"):
                found.setdefault(path.relative_to(root).as_posix(), path.read_text(encoding="utf-8"))
    return found


def _copy_file(source, dest, output, written):
    dest = _under(output, dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(source.read_bytes())
    written.append(dest.relative_to(output).as_posix())


def _write(path, text, output, written):
    path = _under(output, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    written.append(path.relative_to(output).as_posix())


def _under(output, path):
    candidate = path.resolve()
    if candidate != output and output not in candidate.parents:
        raise ExportError(f"Refusing to write {candidate} outside {output}.")
    return candidate


def _check_output(output):
    output = output.resolve()
    base = getattr(settings, "BASE_DIR", None)
    if base is not None:
        base = Path(base).resolve()
        if output == base or output in base.parents:
            raise ExportError(f"Refusing to export into {output}.")
    if output == Path(output.anchor):
        raise ExportError(f"Refusing to export into {output}.")
    return output


def _previous_files(path):
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    files = data.get("files", [])
    if not isinstance(files, list):
        return []
    return [item for item in files if isinstance(item, str)]


def _delete_stale(output, previous, written):
    keep = set(written)
    for relative in previous:
        if relative in keep or not relative or ".." in Path(relative).parts:
            continue
        if relative.startswith(("/", "\\")):
            continue
        path = (output / relative).resolve()
        if path != output and output not in path.parents:
            continue
        if path.is_file():
            path.unlink()
    for dirpath, _dirnames, _filenames in os.walk(output, topdown=False):
        current = Path(dirpath)
        if current != output and not any(current.iterdir()):
            current.rmdir()
