from django.urls import path

from . import views

urlpatterns = [
    path("leads", views.leads, name="api-leads"),
    path("contacts/<uuid:contact_id>/qualification-context", views.qualification_context, name="api-qual-context"),
    path("contacts/<uuid:contact_id>/company", views.contact_company, name="api-contact-company"),
    path("contacts/<uuid:contact_id>/qualifications", views.qualifications, name="api-qualifications"),
    path("tasks", views.tasks, name="api-tasks"),
    path("events", views.events, name="api-events"),
]
