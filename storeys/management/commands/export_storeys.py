from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from storeys.collect import write_export
from storeys.conf import get_config
from storeys.export import ExportError, export_routes


class Command(BaseCommand):
    help = "Write storeys vONE URL modules, Jinja2 templates, and static files."

    def add_arguments(self, parser):
        parser.add_argument("--output", help="Directory to write. Defaults to STOREYS['OUTPUT'].")
        parser.add_argument("--client", metavar="DIR", help="Collect and boot-check a public client directory.")
        parser.add_argument(
            "--precompile",
            action="store_true",
            help="Also write compiled.js. Needs STOREYS['JS'] or STOREYS_JS.",
        )

    def handle(self, *args, **options):
        try:
            project = export_routes()
            output = Path(options["output"]) if options["output"] else get_config()["OUTPUT"]
            manifest = write_export(
                project, output, precompile=options["precompile"], client=options["client"]
            )
        except ExportError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Exported {manifest['routeCount']} routes to {output}")
        if "shell" in manifest:
            self.stdout.write(f"Boot verified: {manifest['shell']} ({len(manifest['sha256'])} hashed files)")
        for note in manifest["notes"]:
            self.stdout.write(note)
        for gap in manifest["gaps"]:
            self.stdout.write(self.style.WARNING(gap))
