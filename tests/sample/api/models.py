from django.db import models


class Receipt(models.Model):
    title = models.CharField(max_length=80)
    payee = models.CharField(max_length=80)
    amount = models.CharField(max_length=20)
    month = models.CharField(max_length=7)


class Line(models.Model):
    receipt = models.ForeignKey(Receipt, on_delete=models.CASCADE, related_name="lines")
    account = models.IntegerField()
    amount = models.CharField(max_length=20)
    locked = models.BooleanField(default=False)
