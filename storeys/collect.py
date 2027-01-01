"""Write the export tree: URL modules, templates, static files, a manifest.

Files listed in a previous manifest and absent from this run are removed.
Anything else in the output directory, including a hand-written ``views.js``,
is left alone.
"""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.staticfiles.finders import get_finder
from django.contrib.staticfiles.utils import get_files

from storeys.client import check_boot
from storeys.conf import get_config
from storeys.emit import render_modules
from storeys.export import ExportError
from storeys.offline import precompile_module
from storeys.version import __version__


def write_export(project, output, *, precompile=False, client=None):
    """Write ``project`` under ``output`` and return the manifest."""
    output = _check_output(Path(output))
    if client is not None:
        client = Path(client).resolve()
        if client == output or client in output.parents or output in client.parents:
            raise ExportError(f"Client source {client} and output {output} must be separate.")
    # A previous export or hand-written output file must never satisfy an
    # import or make its way into compiled.js. Publish the manifest last.
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        manifest = _build(project, stage, precompile, client)
        if client is not None:
            check_boot(stage, manifest)
        _publish(stage, output, manifest)
        return manifest


def _publish(stage, output, manifest):
    output.mkdir(parents=True, exist_ok=True)
    previous = set(_previous_files(output / "manifest.json"))
    destinations = {}
    for relative in manifest["files"]:
        dest = _under(output, output / relative)
        if "shell" in manifest and dest.exists() and relative not in previous:
            raise ExportError(f"Refusing to replace a file not owned by the export: {dest}")
        destinations[relative] = dest
    marker = destinations.pop("manifest.json")
    for relative, dest in destinations.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(stage / relative, dest)
    _delete_stale(output, previous, manifest["files"])
    shutil.copyfile(stage / "manifest.json", marker)


def _build(project, output, precompile, client):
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
    if client is not None:
        _collect_client(client, output, written)
    files = sorted(set(written))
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
        "registerCache": _register_cache(files),
        "routeCount": len(project.routes),
        "files": sorted([*files, "manifest.json"]),
        "sha256": {
            path: hashlib.sha256((output / path).read_bytes()).hexdigest() for path in files
        },
    }
    if client is not None:
        manifest["shell"] = "index.html"
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


_SHELL_SUFFIXES = {".html", ".js", ".mjs", ".css"}


def _register_cache(written):
    """Paths the storeys service worker can precache. Same suffixes as worker.js."""
    return sorted(path for path in written if Path(path).suffix in _SHELL_SUFFIXES)


def _view_modules(project):
    found = []
    for module in project.modules.values():
        if module.key.startswith("<inline:"):
            continue
        for specifier, names in module.view_exports.items():
            found.append({"module": specifier, "exports": list(names)})
    return found


def _collect_client(client, output, written):
    if not (client / "index.html").is_file():
        raise ExportError(f"Missing client shell: {client / 'index.html'}")
    js = get_config()["JS"]
    if not js:
        raise ExportError("Set STOREYS['JS'] or STOREYS_JS to a storeys checkout for --client.")
    if not (js / "storeys/index.js").is_file():
        raise ExportError(f"Missing storeys entry: {js / 'storeys/index.js'}")
    for source in (js / "storeys").rglob("*.js"):
        _copy_file(source, output / "vendor" / source.relative_to(js), output, written)
    for source in (js / "node_modules/nunjucks/browser/nunjucks.min.js", js / "vendor/nunjucks-esm.js"):
        if not source.is_file():
            raise ExportError(f"Missing {source}. Run npm install in the storeys checkout.")
        _copy_file(source, output / "vendor" / source.name, output, written)
    reserved = {*written, "manifest.json"}
    for source in client.rglob("*"):
        relative = source.relative_to(client)
        if any(part.startswith(".") for part in relative.parts):
            continue
        if source.is_symlink():
            raise ExportError(f"Symlinks are not supported in client assets: {source}")
        if source.is_file():
            if relative.as_posix() in reserved:
                raise ExportError(f"Client file conflicts with export: {relative}")
            _copy_file(source, output / relative, output, written)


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
