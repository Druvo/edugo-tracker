from django.contrib.auth import views as auth_views
from django.urls import path

from django.conf import settings
from django.views.generic import RedirectView

from . import more, public, views

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("login/", views.Login.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("app/password/", views.ChangePassword.as_view(), name="password_change"),
    path("app/", views.dashboard, name="dashboard"),
    path("app/profile/", views.profile, name="profile"),
    path("app/programmes/", views.programmes, name="programmes"),
    path("app/programmes/add/", views.add_programme, name="add_programme"),
    path("app/programmes/<int:pk>/track/", views.track, name="track"),
    path("app/programmes/<int:pk>/edit/", views.edit_listing, {"kind": "programme"}, name="edit_programme"),
    path("app/programmes/<int:pk>/delete/", views.delete_listing, {"kind": "programme"}, name="delete_programme"),
    path("app/scholarships/<int:pk>/edit/", views.edit_listing, {"kind": "scholarship"}, name="edit_scholarship"),
    path("app/scholarships/<int:pk>/delete/", views.delete_listing, {"kind": "scholarship"},
         name="delete_scholarship"),
    path("app/scholarships/", RedirectView.as_view(pattern_name="public_scholarships", query_string=True),
         name="scholarships"),
    path("app/scholarships/saved/", more.saved_scholarships, name="saved_scholarships"),
    path("app/scholarships/<int:pk>/save/", more.save_scholarship, name="save_scholarship"),
    path("app/for-you/", more.for_you, name="for_you"),
    path("app/visas/", more.visas, name="visas"),
    path("app/visas/<slug:slug>/", more.visa, name="visa"),
    path("app/tasks/", more.tasks, name="tasks"),
    path("app/contacts/", more.contacts, name="contacts"),
    path("app/contacts/<int:pk>/", more.contacts, name="contact"),
    path("app/email/confirm/", more.send_confirmation, name="send_confirmation"),
    path("confirm/<str:token>/", more.confirm_email, name="confirm_email"),
    path("countries/", public.countries, name="countries"),
    path("countries/<slug:slug>/", public.country, name="country"),
    path("scholarships/", public.scholarships, name="public_scholarships"),
    path("scholarships/<int:pk>/", public.scholarship, name="public_scholarship"),
    path("programmes/", public.programmes, name="public_programmes"),
    path("check/", public.check, name="check"),
    path("cost/", public.cost, name="cost"),
    path("privacy/", public.privacy, name="privacy"),
    path("robots.txt", public.robots, name="robots"),
    path("sitemap.xml", public.sitemap, name="sitemap"),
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

if settings.EMAIL_ENABLED:  # password reset needs a mail server
    urlpatterns += [
        path("reset/", auth_views.PasswordResetView.as_view(), name="password_reset"),
        path("reset/sent/", auth_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
        path("reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
        path("reset/done/", auth_views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    ]
