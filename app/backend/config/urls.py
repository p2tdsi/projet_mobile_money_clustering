from api import views
from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/login/", views.connexion_utilisateur),
    path("api/dashboard/", views.obtenir_dashboard),
    path("api/predire/", views.predire_client),
    path("api/importer-csv/", views.importer_csv_operateur),
    path("api/statut-compte/", views.changer_statut_compte),
    path("api/audit/", views.obtenir_et_verifier_audit),
]
