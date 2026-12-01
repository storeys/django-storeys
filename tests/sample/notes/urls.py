from django.urls import path, re_path

from tests.sample.notes.views import LegacyNote, Note, Secret, Tag

app_name = "notes"

urlpatterns = [
    path("note/<int:pk>/", Note.as_view(), name="note"),
    path("tag/<slug:slug>/", Tag.as_view(), name="tag"),
    re_path(r"^legacy/(?P<code>[0-9]{4})/$", LegacyNote.as_view(), name="legacy"),
    path("plain/", Note.as_view()),
    path("secret/", Secret.as_view(), name="secret"),
]
