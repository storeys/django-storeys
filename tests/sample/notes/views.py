from django.views.generic import TemplateView


class Note(TemplateView):
    template_name = "notes/note.html"
    storeys_target = "#note"


class Tag(TemplateView):
    template_name = "notes/tag.html"
    storeys_target = "#note"


class LegacyNote(TemplateView):
    template_name = "notes/legacy.html"
    storeys_target = "#note"


class Secret(TemplateView):
    template_name = "notes/secret.html"
    storeys_target = "#note"
    storeys_export = False


class Bare(TemplateView):
    """Hash view with no target. Exporting it must fail."""

    template_name = "notes/note.html"
