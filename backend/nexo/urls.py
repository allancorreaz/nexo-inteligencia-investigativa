import os

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("api/", include("core.urls")),
]

# O admin do Django só existe se for ligado de propósito (NEXO_ENABLE_ADMIN=1).
# Em produção ele fica desligado: o painel é de consulta e o login usa a API.
if os.getenv("NEXO_ENABLE_ADMIN", "0") == "1":
    urlpatterns.insert(0, path("admin/", admin.site.urls))
