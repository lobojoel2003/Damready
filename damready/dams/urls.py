from django.urls import path

from damready.dams import views

app_name = "dams"

urlpatterns = [
    path("new/", views.dam_new, name="new"),
    path("new/claim/", views.dam_claim, name="claim"),
    path("new/manual/", views.dam_manual, name="manual"),
    path("nid/search/", views.nid_search, name="nid_search"),
    path("<int:pk>/", views.dam_detail, name="detail"),
    path("<int:pk>/edit/", views.dam_edit, name="edit"),
    path("<int:pk>/refresh/", views.dam_refresh_from_nid, name="refresh"),
]
