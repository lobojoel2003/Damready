from django.urls import path

from damready.inundation import views

app_name = "inundation"

urlpatterns = [
    path("<int:pk>/map/", views.editor, name="editor"),
    path("<int:pk>/map/upload/", views.upload, name="upload"),
    path("<int:pk>/map/<int:map_pk>/delete/", views.delete_map, name="delete_map"),
    path("<int:pk>/map/data.geojson", views.plan_geojson_view, name="geojson"),
    path("<int:pk>/map/features/", views.features_api, name="features"),
    path("<int:pk>/map/features/<int:feature_pk>/", views.feature_api, name="feature"),
]
