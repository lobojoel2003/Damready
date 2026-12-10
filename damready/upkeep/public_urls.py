from django.urls import path

from damready.upkeep import views

app_name = "confirm"

urlpatterns = [
    path("<uuid:token>/", views.confirm_contact, name="contact"),
]
