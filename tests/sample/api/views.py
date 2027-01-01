from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from tests.sample.api.models import Line, Receipt


class ReceiptList(APIView):
    def get(self, request):
        return Response([_receipt(row) for row in Receipt.objects.order_by("id")])

    def post(self, request):
        row = Receipt.objects.create(
            title=request.data.get("title") or "",
            payee=_normalize_payee(request.data.get("payee") or ""),
            amount=request.data.get("amount") or "0.00",
            month=request.data.get("month") or "",
        )
        return Response(_receipt(row), status=status.HTTP_201_CREATED)


class ReceiptDetail(APIView):
    def get(self, request, pk):
        return Response(_receipt(Receipt.objects.get(pk=pk)))

    def patch(self, request, pk):
        row = Receipt.objects.get(pk=pk)
        if "payee" in request.data:
            row.payee = _normalize_payee(request.data.get("payee") or "")
        if "title" in request.data:
            row.title = request.data.get("title") or row.title
        row.save()
        if request.data.get("explode"):
            raise RuntimeError("receipt write exploded")
        return Response(_receipt(row))

    def delete(self, request, pk):
        Receipt.objects.filter(pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LineList(APIView):
    def get(self, request):
        return Response([_line(row) for row in Line.objects.order_by("id")])

    def post(self, request):
        row = Line.objects.create(
            receipt_id=request.data.get("receipt"),
            account=int(request.data.get("account") or 0),
            amount=request.data.get("amount") or "0.00",
        )
        return Response(_line(row), status=status.HTTP_201_CREATED)


class LineDetail(APIView):
    def get(self, request, pk):
        return Response(_line(Line.objects.get(pk=pk)))

    def patch(self, request, pk):
        row = Line.objects.get(pk=pk)
        if row.locked:
            raise PermissionDenied("Line is locked.")
        if "account" in request.data:
            account = int(request.data.get("account"))
            if account == 0:
                raise ValidationError({"account": ["Unknown account"]})
            row.account = account
        if "amount" in request.data:
            row.amount = request.data.get("amount")
        row.save()
        return Response(_line(row))

    def delete(self, request, pk):
        Line.objects.filter(pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _normalize_payee(value):
    return " ".join(str(value).split())


def _receipt(row):
    return {
        "id": row.id,
        "title": row.title,
        "payee": row.payee,
        "amount": row.amount,
        "month": row.month,
    }


def _line(row):
    return {
        "id": row.id,
        "receipt": row.receipt_id,
        "account": row.account,
        "amount": row.amount,
    }
