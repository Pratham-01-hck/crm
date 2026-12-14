from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from accounts import views as account_views
from activities import views as activity_views
from contacts import views as contact_views
from deals import views as deal_views
from workspaces import views as workspace_views

urlpatterns = [
    path("", workspace_views.home, name="home"),
    path("healthz", workspace_views.healthz, name="healthz"),
    path("deals/new/", deal_views.new_deal, name="deal-new"),
    path("deals/<uuid:deal_id>/", deal_views.deal_detail, name="deal-detail"),
    path("deals/<uuid:deal_id>/stage", deal_views.move_stage, name="deal-stage"),
    path("deals/<uuid:deal_id>/edit", deal_views.edit_deal, name="deal-edit"),
    path("deals/<uuid:deal_id>/notes", deal_views.add_note, name="deal-note"),
    path("deals/<uuid:deal_id>/tasks", deal_views.add_task, name="deal-task"),
    path("contacts/", contact_views.contact_list, name="contacts"),
    path("contacts/<uuid:contact_id>/", contact_views.contact_detail, name="contact-detail"),
    path("tasks/", activity_views.task_list, name="tasks"),
    path("tasks/<uuid:task_id>/toggle", activity_views.toggle_task, name="task-toggle"),
    path("activity/", activity_views.activity_feed, name="activity"),
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("signup/", account_views.signup, name="signup"),
    path("demo/", account_views.demo_login, name="demo-login"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.urls")),
]
