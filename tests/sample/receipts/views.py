from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.views.generic import TemplateView


class ReceiptList(TemplateView):
    template_name = "receipts/list.html"


class ReceiptDetail(LoginRequiredMixin, TemplateView):
    template_name = "receipts/detail.html"
    storeys_target = "#main"


class Secret(TemplateView):
    template_name = "receipts/secret.html"
    storeys_export = False


def api_receipts(request):
    return HttpResponse("[]")


api_receipts.storeys_login_required = True
api_receipts.storeys_js = "./views.js"
