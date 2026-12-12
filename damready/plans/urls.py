from django.urls import path

from damready.plans import views

app_name = "plans"

urlpatterns = [
    path("<int:pk>/", views.plan_detail, name="detail"),
    path("<int:pk>/settings/", views.plan_settings, name="settings"),
    path("<int:pk>/text/", views.plan_text, name="text"),
    path("<int:pk>/contacts/", views.contacts, name="contacts"),
    path("<int:pk>/contacts/<int:contact_pk>/", views.contact_edit, name="contact_edit"),
    path("<int:pk>/contacts/state-numbers/", views.add_agency_contacts, name="add_agency_contacts"),
    path("<int:pk>/flowchart/<str:level>/", views.calltree_builder, name="calltree"),
    path("<int:pk>/flowchart/<str:level>/data/", views.calltree_api, name="calltree_api"),
    path("<int:pk>/flowchart/<str:level>/seed/", views.calltree_seed, name="calltree_seed"),
    path("<int:pk>/flowchart/<str:level>/flowchart.svg", views.calltree_svg, name="calltree_svg"),
    path("<int:pk>/holders/", views.holders, name="holders"),
    path("<int:pk>/publish/", views.publish, name="publish"),
]
