from django.urls import path

from damready.documents import views

app_name = "documents"

urlpatterns = [
    path("<int:pk>/eap.pdf", views.plan_pdf, name="plan_pdf"),
    path("<int:pk>/field-card.pdf", views.field_card_pdf, name="field_card"),
    path("<int:pk>/revisions/<int:version>.pdf", views.revision_pdf, name="revision_pdf"),
]
