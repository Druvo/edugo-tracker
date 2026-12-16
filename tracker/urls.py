from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("login/", views.Login.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("app/", views.dashboard, name="dashboard"),
    path("app/profile/", views.profile, name="profile"),
    path("app/programmes/", views.programmes, name="programmes"),
    path("app/programmes/add/", views.add_programme, name="add_programme"),
    path("app/programmes/<int:pk>/track/", views.track, name="track"),
    path("app/scholarships/", views.scholarships, name="scholarships"),
    path("app/scholarships/add/", views.add_scholarship, name="add_scholarship"),
    path("app/check/<slug:kind>/<int:pk>/", views.check_page, name="check_page"),
    path("app/applications/<int:pk>/", views.application, name="application"),
    path("app/applications/<int:pk>/checklist/", views.checklist, name="checklist"),
    path("app/applications/<int:pk>/statement/", views.statement, name="statement"),
    path("app/applications/<int:pk>/remove/", views.remove_application, name="remove_application"),
    path("app/statements/<int:pk>/download/", views.statement_download, name="statement_download"),
    path("app/offers/", views.offers, name="offers"),
    path("app/documents/", views.my_documents, name="documents"),
    path("app/documents/<int:pk>/download/", views.document_download, name="document_download"),
    path("app/documents/<int:pk>/delete/", views.document_delete, name="document_delete"),
    path("app/calendar.ics", views.calendar, name="calendar"),
    path("app/export/", views.export, name="export"),
    path("app/delete-account/", views.delete_account, name="delete_account"),
]
