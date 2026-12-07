
from django.urls import path

from .api_views import donation_list_create

app_name = "donasi_api"

urlpatterns = [
    path("", donation_list_create, name="list_create"),
]
