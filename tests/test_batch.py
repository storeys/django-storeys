import json

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from tests.sample.api.models import Line, Receipt


class BatchTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.receipt = Receipt.objects.create(
            title="Coffee", payee="Blue Bottle", amount="4.50", month="2026-11"
        )
        self.line11 = Line.objects.create(receipt=self.receipt, account=45, amount="4.00")
        self.line12 = Line.objects.create(receipt=self.receipt, account=67, amount="0.50")

    def post_batch(self, operations):
        return self.client.post(
            "/api/batch/",
            data=json.dumps(operations),
            content_type="application/json",
        )

    def test_direct_patch_and_batch_patch_use_the_same_view(self):
        direct = self.client.patch(
            f"/api/receipts/{self.receipt.id}/",
            data=json.dumps({"payee": "  Direct   Payee "}),
            content_type="application/json",
        )
        self.assertEqual(direct.status_code, 200)
        self.assertEqual(direct.json()["payee"], "Direct Payee")
        self.receipt.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Direct Payee")

        batched = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "  Batch   Payee "}},
        ])
        self.assertEqual(batched.status_code, 200)
        self.assertEqual(batched.json()["results"][0]["data"]["payee"], "Batch Payee")
        self.receipt.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Batch Payee")

    def test_drf_400_on_line_12_rolls_back_the_payee_write(self):
        response = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "  Juniper   Foods "}},
            {"method": "PATCH", "url": f"/api/lines/{self.line12.id}/", "data": {"account": 0}},
        ])
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertIsNone(body["results"][0]["data"])
        self.assertTrue(body["results"][0]["rolled_back"])
        self.assertEqual(body["results"][1]["index"], 1)
        self.assertEqual(body["results"][1]["data"]["account"], ["Unknown account"])
        self.receipt.refresh_from_db()
        self.line12.refresh_from_db()
        self.line11.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Blue Bottle")
        self.assertEqual(self.line12.account, 67)
        self.assertEqual(self.line11.account, 45)

    def test_permission_denied_on_line_12_rolls_back(self):
        self.line12.locked = True
        self.line12.save()
        response = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "Juniper Foods"}},
            {"method": "PATCH", "url": f"/api/lines/{self.line12.id}/", "data": {"account": 89}},
        ])
        self.assertEqual(response.status_code, 403)
        self.receipt.refresh_from_db()
        self.line12.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Blue Bottle")
        self.assertEqual(self.line12.account, 67)

    @patch("tests.sample.api.views.LineDetail.patch")
    @patch("storeys.batch.logger")
    def test_exception_rolls_back_and_stops(self, logger, next_view):
        response = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "Juniper Foods", "explode": True}},
            {"method": "PATCH", "url": f"/api/lines/{self.line12.id}/", "data": {"account": 89}},
        ])
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("receipt write exploded", response.content.decode())
        next_view.assert_not_called()
        self.receipt.refresh_from_db()
        self.line12.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Blue Bottle")
        self.assertEqual(self.line12.account, 67)

    def test_corrected_retry_commits_normalized_payee_and_leaves_line_11(self):
        rejected = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "  Juniper   Foods "}},
            {"method": "PATCH", "url": f"/api/lines/{self.line12.id}/", "data": {"account": 0}},
        ])
        self.assertEqual(rejected.status_code, 400)
        saved = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "  Juniper   Foods "}},
            {"method": "PATCH", "url": f"/api/lines/{self.line12.id}/", "data": {"account": 89}},
        ])
        self.assertEqual(saved.status_code, 200)
        self.receipt.refresh_from_db()
        self.line12.refresh_from_db()
        self.line11.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Juniper Foods")
        self.assertEqual(self.line12.account, 89)
        self.assertEqual(self.line11.account, 45)
        self.assertEqual(saved.json()["results"][0]["data"]["payee"], "Juniper Foods")

    def test_collection_post_and_detail_delete(self):
        created = self.post_batch([
            {"method": "POST", "url": "/api/lines/", "data": {"receipt": self.receipt.id, "account": 12, "amount": "1.00"}},
        ])
        self.assertEqual(created.status_code, 200)
        line_id = created.json()["results"][0]["data"]["id"]
        self.assertTrue(Line.objects.filter(pk=line_id, account=12).exists())
        deleted = self.post_batch([
            {"method": "DELETE", "url": f"/api/lines/{line_id}/", "data": None},
        ])
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(Line.objects.filter(pk=line_id).exists())

    def test_external_recursive_and_unapproved_targets_are_rejected(self):
        external = self.post_batch([
            {"method": "PATCH", "url": "https://evil.example/api/receipts/1/", "data": {"payee": "X"}},
        ])
        self.assertEqual(external.status_code, 400)
        recursive = self.post_batch([
            {"method": "POST", "url": "/api/batch/", "data": []},
        ])
        self.assertEqual(recursive.status_code, 400)
        unapproved = self.post_batch([
            {"method": "PATCH", "url": "/receipts/1/", "data": {"payee": "X"}},
        ])
        self.assertEqual(unapproved.status_code, 400)
        self.receipt.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Blue Bottle")

    def test_redirect_and_unapproved_method_fail_at_their_index(self):
        from django.http import HttpResponseRedirect

        first = {"method": "PATCH", "url": f"/api/receipts/{self.receipt.pk}/", "data": {"payee": "X"}}
        for method in ("PATCH", "POST"):
            with patch("tests.sample.api.views.LineDetail.patch", return_value=HttpResponseRedirect("/login/")):
                response = self.post_batch([first, {"method": method, "url": f"/api/lines/{self.line12.pk}/"}])
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["results"][-1]["index"], 1)
            self.receipt.refresh_from_db()
            self.assertEqual(self.receipt.payee, "Blue Bottle")

    @override_settings(STOREYS={"BATCH_ROUTES": [{"name": "receipt-detail", "methods": ["PATCH"]}]})
    def test_unqualified_name_does_not_enable_namespaced_route(self):
        response = self.post_batch([{"method": "PATCH", "url": f"/api/receipts/{self.receipt.pk}/"}])
        self.assertEqual(response.status_code, 400)

    def test_conflict_has_same_headers_query_and_form_errors(self):
        from rest_framework.response import Response

        def conflict(request, pk):
            self.assertEqual(request.headers["If-Match"], "old")
            self.assertEqual(request.query_params["version"], "7")
            return Response({"non_field_errors": ["Stale record"]}, status=409)

        path = f"/api/lines/{self.line12.pk}/?version=7"
        with patch("tests.sample.api.views.LineDetail.patch", side_effect=conflict):
            direct = self.client.patch(path, HTTP_IF_MATCH="old")
            batch = self.client.post("/api/batch/", [{"method": "PATCH", "url": path}],
                                     content_type="application/json", HTTP_IF_MATCH="old")
        self.assertEqual(batch.status_code, direct.status_code)
        self.assertEqual(batch.json()["form"], ["Stale record"])
        self.assertEqual(batch.json()["results"][0]["data"], direct.json())


class CallerTests(TestCase):
    def setUp(self):
        self.receipt = Receipt.objects.create(title="Coffee", payee="Blue Bottle", amount="4.50", month="2026-11")
        self.path = f"/api/receipts/{self.receipt.pk}/"

    def compare(self, client, expected, **headers):
        data = {"payee": "Changed"}
        direct = client.patch(self.path, data, content_type="application/json", **headers)
        self.assertEqual(direct.status_code, expected)
        batch = client.post("/api/batch/", [{"method": "PATCH", "url": self.path, "data": data}],
                            content_type="application/json", **headers)
        self.assertEqual(batch.status_code, expected)
        self.receipt.refresh_from_db()
        self.assertEqual(self.receipt.payee, "Blue Bottle")

    def test_session_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(get_user_model().objects.create_user(username="operator"))
        self.compare(client, 403)

    def test_basic_auth(self):
        self.compare(self.client, 403, HTTP_AUTHORIZATION="Basic invalid")
