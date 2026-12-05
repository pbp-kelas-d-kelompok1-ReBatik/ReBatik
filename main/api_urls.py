from django.urls import path

from main import api_views

app_name = "api_auth"

urlpatterns = [
    path("csrf/", api_views.csrf, name="csrf"),
    path("login/", api_views.login_api, name="login"),
    path("register/", api_views.register_api, name="register"),
    path("logout/", api_views.logout_api, name="logout"),
    path("google/", api_views.google_login_api, name="google"),
    path("password-reset/", api_views.password_reset_api, name="password-reset"),
    path(
        "password-reset/confirm/",
        api_views.password_reset_confirm_api,
        name="password-reset-confirm",
    ),
    path("me/", api_views.me, name="me"),
    path("delete-account/", api_views.delete_account_api, name="delete-account"),
    # Notifikasi (login)
    path("notifications/", api_views.notification_list, name="notification-list"),
    path("notifications/read-all/", api_views.notification_read_all, name="notification-read-all"),
    path("notifications/<int:pk>/read/", api_views.notification_read, name="notification-read"),
]
