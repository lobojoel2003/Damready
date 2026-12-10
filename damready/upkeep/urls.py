from django.urls import path

from damready.upkeep import views

app_name = "upkeep"

urlpatterns = [
    path("<int:pk>/upkeep/", views.overview, name="overview"),
    path("<int:pk>/upkeep/contacts/request-all/", views.contact_request_all, name="request_all"),
    path("<int:pk>/upkeep/contacts/<int:contact_pk>/request/", views.contact_request, name="contact_request"),
    path(
        "<int:pk>/upkeep/contacts/<int:contact_pk>/confirmed/",
        views.contact_confirmed_by_phone,
        name="contact_confirmed",
    ),
    path("<int:pk>/upkeep/exercises/", views.exercise_schedule, name="exercise_schedule"),
    path("<int:pk>/upkeep/exercises/<int:exercise_pk>/", views.exercise_log, name="exercise_log"),
    path("<int:pk>/upkeep/reviews/", views.review_new, name="review_new"),
]
