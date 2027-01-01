"""Apply one online Save through the host's real views.

The host mounts ``BatchView`` and lists the routes a batch may call in
``STOREYS['BATCH_ROUTES']``. Each operation is resolved with Django's
resolver and run in process as the caller. The whole list runs in one
``transaction.atomic()``. A returned 4xx or 5xx rolls the transaction
back. The response never reports a rolled-back write as committed.
"""

import json
from urllib.parse import urlparse

from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.urls import Resolver404, resolve
from django.views import View

from storeys.conf import get_config

ALLOWED_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


class BatchView(View):
    http_method_names = ["post"]

    def post(self, request):
        try:
            operations = json.loads(request.body.decode() or "null")
        except json.JSONDecodeError:
            return JsonResponse({"form": ["Batch body must be JSON."]}, status=400)
        if not isinstance(operations, list) or not operations:
            return JsonResponse({"form": ["Batch body must be a non-empty array."]}, status=400)

        results = []
        try:
            with transaction.atomic():
                for index, operation in enumerate(operations):
                    result = self._dispatch_one(request, operation, index)
                    results.append(result)
                    if result["status"] >= 400:
                        transaction.set_rollback(True)
                        return JsonResponse(
                            {
                                "form": _form_errors(result["data"]),
                                "results": results,
                            },
                            status=result["status"] if result["status"] >= 400 else 400,
                        )
        except BatchRejected as exc:
            return JsonResponse({"form": [str(exc)], "results": results}, status=400)
        return JsonResponse({"results": results})

    def _dispatch_one(self, request, operation, index):
        if not isinstance(operation, dict):
            raise BatchRejected(f"Operation {index} must be an object.")
        method = str(operation.get("method") or "").upper()
        url = operation.get("url")
        if method not in ALLOWED_METHODS:
            raise BatchRejected(f"Operation {index} needs POST, PATCH, PUT, or DELETE.")
        path = _local_path(url)
        if path.rstrip("/").endswith("/batch") or path.rstrip("/").endswith("/api/batch"):
            raise BatchRejected("A batch cannot dispatch another batch.")
        try:
            match = resolve(path)
        except Resolver404 as exc:
            raise BatchRejected(f"Operation {index} does not match a local route.") from exc
        if not _route_allowed(match, method):
            raise BatchRejected(f"Operation {index} is not an enabled batch route.")

        inner = _inner_request(request, method, path, operation.get("data"))
        try:
            response = match.func(inner, *match.args, **match.kwargs)
        except Exception as exc:
            return {
                "index": index,
                "method": method,
                "url": url,
                "status": 500,
                "data": {"form": [str(exc)]},
            }
        if hasattr(response, "render") and not getattr(response, "is_rendered", True):
            response.render()
        return {
            "index": index,
            "method": method,
            "url": url,
            "status": response.status_code,
            "data": _response_data(response),
        }


class BatchRejected(Exception):
    """The batch cannot be dispatched. The transaction rolls back."""


def _route_allowed(match, method):
    allowed = get_config()["BATCH_ROUTES"]
    names = {match.view_name, match.url_name}
    for route in allowed:
        if route["name"] in names and method in route["methods"]:
            return True
    return False


def _local_path(url):
    if not isinstance(url, str) or not url:
        raise BatchRejected("Each operation needs a local url.")
    parsed = urlparse(url)
    if parsed.scheme or parsed.netloc:
        raise BatchRejected("Batch urls must be local paths.")
    path = parsed.path or url
    if not path.startswith("/"):
        path = "/" + path
    return path


def _inner_request(request, method, path, data):
    from django.test import RequestFactory

    body = b"" if data is None else json.dumps(data).encode()
    factory = RequestFactory()
    inner = factory.generic(
        method,
        path,
        data=body,
        content_type="application/json",
    )
    if hasattr(request, "user"):
        inner.user = request.user
    inner.session = getattr(request, "session", None)
    if request.META.get("HTTP_X_CSRFTOKEN"):
        inner.META["HTTP_X_CSRFTOKEN"] = request.META["HTTP_X_CSRFTOKEN"]
    if request.META.get("CSRF_COOKIE"):
        inner.META["CSRF_COOKIE"] = request.META["CSRF_COOKIE"]
    inner._dont_enforce_csrf_checks = getattr(request, "_dont_enforce_csrf_checks", False)
    # The outer batch POST already passed CSRF. Inner writes reuse that caller.
    inner.csrf_processing_done = True
    return inner


def _response_data(response):
    if isinstance(response, JsonResponse) or response.get("Content-Type", "").startswith("application/json"):
        try:
            return json.loads(response.content.decode() or "null")
        except json.JSONDecodeError:
            return response.content.decode()
    if hasattr(response, "data"):
        return response.data
    if response.status_code == 204 or not response.content:
        return None
    return response.content.decode()


def _form_errors(data):
    if isinstance(data, dict):
        if data.get("form"):
            return data["form"]
        if data.get("non_field_errors"):
            return data["non_field_errors"]
        if data.get("detail"):
            return [data["detail"]]
    return None
