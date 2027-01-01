"""Apply one online Save through explicitly enabled synchronous JSON views."""

import json
import logging
from urllib.parse import urlsplit

from asgiref.sync import iscoroutinefunction
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, JsonResponse
from django.test import RequestFactory
from django.urls import Resolver404, resolve
from django.views import View

from storeys.conf import get_config

logger = logging.getLogger(__name__)
ALLOWED_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


class BatchRejected(Exception):
    """Invalid operation or target."""


class BatchView(View):
    http_method_names = ["post"]

    def post(self, request):
        try:
            operations = json.loads(request.body.decode() or "null")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"form": ["Batch body must be JSON."]}, status=400)
        if not isinstance(operations, list) or not operations:
            return JsonResponse({"form": ["Batch body must be a non-empty array."]}, status=400)

        results = []
        with transaction.atomic():
            for index, operation in enumerate(operations):
                try:
                    result = self._dispatch_one(request, operation)
                except BatchRejected as exc:
                    result = _failure(400, str(exc))
                except PermissionDenied:
                    result = _failure(403, "Permission denied.")
                except Http404:
                    result = _failure(404, "Not found.")
                except Exception:
                    logger.exception("Batch operation %s failed", index)
                    result = _failure(500, "Operation failed.")
                result["index"] = index
                if not 200 <= result["status"] < 300:
                    transaction.set_rollback(True)
                    for previous in results:
                        previous.update(data=None, rolled_back=True)
                    return JsonResponse(
                        {"form": _form_errors(result["data"]), "results": [*results, result]},
                        status=result["status"],
                    )
                results.append(result)
            return JsonResponse({"results": results})

    def _dispatch_one(self, request, operation):
        if not isinstance(operation, dict):
            raise BatchRejected("Each operation must be an object.")
        method = str(operation.get("method") or "").upper()
        url = operation.get("url")
        if method not in ALLOWED_METHODS:
            raise BatchRejected("Expected POST, PATCH, PUT, or DELETE.")
        if not isinstance(url, str) or not url.startswith("/") or url.startswith("//"):
            raise BatchRejected("Expected a local absolute path.")
        if "#" in url or "\\" in url or any(ord(char) < 32 for char in url):
            raise BatchRejected("Invalid local path.")

        inner = _inner_request(request, method, url, operation.get("data"))
        try:
            match = resolve(inner.path_info, getattr(request, "urlconf", None))
        except Resolver404 as exc:
            raise BatchRejected("No matching local route.") from exc
        view_class = getattr(match.func, "view_class", None)
        if view_class and issubclass(view_class, BatchView):
            raise BatchRejected("A batch cannot dispatch another batch.")
        if not match.url_name or not any(
            route["name"] == match.view_name and method in route["methods"]
            for route in get_config()["BATCH_ROUTES"]
        ):
            raise BatchRejected("This batch route or method is not enabled.")
        if iscoroutinefunction(match.func):
            raise BatchRejected("Batch routes must be synchronous.")

        inner.resolver_match = match
        response = match.func(inner, *match.args, **match.kwargs)
        if hasattr(response, "render") and not getattr(response, "is_rendered", True):
            response.render()
        if response.status_code < 200 or 300 <= response.status_code < 400:
            return _failure(400, "Batch operations cannot redirect.")
        return {
            "method": method,
            "url": url,
            "status": response.status_code,
            "data": _response_data(response),
        }


def _failure(status, message):
    return {"status": status, "data": {"form": [message]}}


def _inner_request(request, method, url, data):
    # Preserve caller headers (including auth, cookies and preconditions). Only
    # the outer request supplies credentials. Each view still runs its checks.
    headers = {k: v for k, v in request.META.items() if k.startswith("HTTP_")}
    headers["QUERY_STRING"] = urlsplit(url).query
    inner = RequestFactory().generic(
        method, url, data=b"" if data is None else json.dumps(data).encode(),
        content_type="application/json", secure=request.is_secure(), **headers,
    )
    for attr in ("user", "session", "urlconf", "_dont_enforce_csrf_checks"):
        if hasattr(request, attr):
            setattr(inner, attr, getattr(request, attr))
    for key in ("CSRF_COOKIE", "REMOTE_ADDR", "SERVER_NAME", "SERVER_PORT"):
        if key in request.META:
            inner.META[key] = request.META[key]
    return inner


def _response_data(response):
    if response.status_code == 204 or not response.content:
        return None
    if "json" in response.get("Content-Type", ""):
        return json.loads(response.content)
    if response.status_code >= 400:
        return {"form": [response.reason_phrase]}
    raise BatchRejected("Expected a JSON response.")


def _form_errors(data):
    if isinstance(data, dict):
        if data.get("form"):
            return data["form"]
        if data.get("non_field_errors"):
            return data["non_field_errors"]
        if data.get("detail"):
            return [data["detail"]]
    return None
