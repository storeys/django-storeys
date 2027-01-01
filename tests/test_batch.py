import json

from django.test import Client, TestCase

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

    def test_exception_rolls_back_and_stops(self):
        response = self.post_batch([
            {"method": "PATCH", "url": f"/api/receipts/{self.receipt.id}/", "data": {"payee": "Juniper Foods", "explode": True}},
            {"method": "PATCH", "url": f"/api/lines/{self.line12.id}/", "data": {"account": 89}},
        ])
        self.assertGreaterEqual(response.status_code, 400)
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
