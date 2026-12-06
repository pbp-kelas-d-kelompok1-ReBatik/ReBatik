from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from main.models import Notification


class AuthAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="budi", password="Pass-12345-xyz")

    def test_csrf_endpoint(self):
        response = self.client.get(reverse("api_auth:csrf"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["csrfToken"])

    def test_login_success_and_me(self):
        response = self.client.post(
            reverse("api_auth:login"),
            {"username": "budi", "password": "Pass-12345-xyz"}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["username"], "budi")
        me = self.client.get(reverse("api_auth:me"))
        self.assertTrue(me.data["is_authenticated"])

    def test_login_wrong_password(self):
        response = self.client.post(
            reverse("api_auth:login"),
            {"username": "budi", "password": "salah"}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_me_anonymous(self):
        self.assertFalse(self.client.get(reverse("api_auth:me")).data["is_authenticated"])

    def test_register(self):
        response = self.client.post(reverse("api_auth:register"), {
            "username": "siti", "password1": "Rahasia-9876-abc", "password2": "Rahasia-9876-abc",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.filter(username="siti").exists())

    def test_register_validation(self):
        response = self.client.post(reverse("api_auth:register"), {
            "username": "siti", "password1": "abc", "password2": "xyz",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password2", response.data)

    def test_logout_requires_csrf_when_session(self):
        client = APIClient(enforce_csrf_checks=True)
        client.login(username="budi", password="Pass-12345-xyz")
        self.assertEqual(client.post(reverse("api_auth:logout")).status_code, 403)

    def test_logout(self):
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.post(reverse("api_auth:logout")).status_code, 200)


    def test_logout_creates_notification(self):
        self.client.force_authenticate(user=self.user)
        self.client.post(reverse("api_auth:logout"))
        self.assertTrue(
            Notification.objects.filter(user=self.user, notification_type="logout").exists()
        )

    def test_login_creates_notification_with_time(self):
        self.client.post(
            reverse("api_auth:login"),
            {"username": "budi", "password": "Pass-12345-xyz"}, format="json",
        )
        notif = Notification.objects.get(user=self.user, notification_type="login")
        self.assertIn("WIB", notif.message)


class DeleteAccountAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="budi", email="budi@example.com", password="Pass-12345-xyz"
        )

    def test_requires_login(self):
        response = self.client.post(reverse("api_auth:delete-account"))
        self.assertIn(response.status_code, (401, 403))

    def test_requires_csrf_when_session(self):
        client = APIClient(enforce_csrf_checks=True)
        client.login(username="budi", password="Pass-12345-xyz")
        self.assertEqual(client.post(reverse("api_auth:delete-account")).status_code, 403)
        self.assertTrue(User.objects.filter(username="budi").exists())

    def test_delete_then_register_again(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(reverse("api_auth:delete-account"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="budi").exists())

        fresh = APIClient()
        again = fresh.post(reverse("api_auth:register"), {
            "username": "budi", "email": "budi@example.com",
            "password1": "Rahasia-9876-abc", "password2": "Rahasia-9876-abc",
        }, format="json")
        self.assertEqual(again.status_code, 201)

    def test_superuser_cannot_be_deleted(self):
        admin = User.objects.create_superuser("admin", "a@example.com", "Pass-12345-xyz")
        self.client.force_authenticate(user=admin)
        self.assertEqual(self.client.post(reverse("api_auth:delete-account")).status_code, 403)
        self.assertTrue(User.objects.filter(username="admin").exists())

    def test_anonymize_frees_username_and_email(self):
        from main.api_views import _anonymize_user

        _anonymize_user(self.user)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertEqual(self.user.email, "")
        self.assertNotEqual(self.user.username, "budi")
        self.assertFalse(User.objects.filter(username="budi").exists())


class NotificationAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="budi", password="Pass-12345-xyz")
        self.other = User.objects.create_user(username="siti", password="Pass-12345-xyz")
        self.n1 = Notification.objects.create(user=self.user, title="A", message="a")
        self.n2 = Notification.objects.create(user=self.user, title="B", message="b", is_read=True)
        self.foreign = Notification.objects.create(user=self.other, title="C", message="c")
        self.list_url = reverse("api_auth:notification-list")
        self.read_all_url = reverse("api_auth:notification-read-all")

    def test_requires_login(self):
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        self.assertEqual(self.client.post(self.read_all_url).status_code, 403)
        url = reverse("api_auth:notification-read", args=[self.n1.pk])
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_list_only_own_notifications(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["unread_count"], 1)
        ids = {item["id"] for item in response.data["results"]}
        self.assertEqual(ids, {self.n1.pk, self.n2.pk})

    def test_list_unread_filter(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.list_url, {"unread": "true"})
        self.assertEqual([item["id"] for item in response.data["results"]], [self.n1.pk])

    def test_mark_read(self):
        self.client.force_authenticate(user=self.user)
        url = reverse("api_auth:notification-read", args=[self.n1.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_read"])
        self.n1.refresh_from_db()
        self.assertTrue(self.n1.is_read)

    def test_cannot_mark_other_users_notification(self):
        self.client.force_authenticate(user=self.user)
        url = reverse("api_auth:notification-read", args=[self.foreign.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.foreign.refresh_from_db()
        self.assertFalse(self.foreign.is_read)

    def test_mark_all_read(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(self.read_all_url)
        self.assertEqual(response.data, {"updated": 1, "unread_count": 0})
        self.foreign.refresh_from_db()
        self.assertFalse(self.foreign.is_read)

    def test_wrong_method(self):
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.post(self.list_url).status_code, 405)
        url = reverse("api_auth:notification-read", args=[self.n1.pk])
        self.assertEqual(self.client.get(url).status_code, 405)


class EmailLoginAndRegisterAPITest(APITestCase):
    """Aplikasi mobile boleh login dengan email dan menyimpan email saat daftar."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="budi", email="Budi@Example.com", password="Pass-12345-xyz"
        )

    def test_login_with_email(self):
        response = self.client.post(
            reverse("api_auth:login"),
            {"username": "budi@example.com", "password": "Pass-12345-xyz"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["username"], "budi")

    def test_login_with_email_wrong_password(self):
        response = self.client.post(
            reverse("api_auth:login"),
            {"username": "budi@example.com", "password": "salah"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_register_saves_email(self):
        response = self.client.post(reverse("api_auth:register"), {
            "username": "siti", "email": "Siti@Example.com",
            "password1": "Rahasia-9876-abc", "password2": "Rahasia-9876-abc",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(User.objects.get(username="siti").email, "siti@example.com")

    def test_register_rejects_used_or_invalid_email(self):
        base = {"username": "siti", "password1": "Rahasia-9876-abc",
                "password2": "Rahasia-9876-abc"}
        used = self.client.post(
            reverse("api_auth:register"), {**base, "email": "budi@example.com"},
            format="json",
        )
        self.assertEqual(used.status_code, 400)
        self.assertIn("email", used.data)
        bad = self.client.post(
            reverse("api_auth:register"), {**base, "email": "bukan-email"},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(User.objects.filter(username="siti").exists())


class PasswordResetAPITest(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # throttle memakai cache
        self.user = User.objects.create_user(
            username="budi", email="budi@example.com", password="Pass-12345-xyz"
        )

    def _code_from_mailbox(self):
        from django.core import mail
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        return next(line for line in body.splitlines() if "." in line and " " not in line)

    def test_request_sends_code_to_registered_email(self):
        from django.core import mail
        response = self.client.post(
            reverse("api_auth:password-reset"), {"email": "BUDI@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mail.outbox[0].to, ["budi@example.com"])
        self.assertIn(".", self._code_from_mailbox())

    def test_unknown_email_same_response_and_no_mail(self):
        from django.core import mail
        response = self.client.post(
            reverse("api_auth:password-reset"), {"email": "tidak@ada.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_email_rejected(self):
        response = self.client.post(
            reverse("api_auth:password-reset"), {"email": "bukan-email"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_confirm_changes_password(self):
        self.client.post(
            reverse("api_auth:password-reset"), {"email": "budi@example.com"},
            format="json",
        )
        uid, token = self._code_from_mailbox().split(".", 1)
        response = self.client.post(
            reverse("api_auth:password-reset-confirm"),
            {"uid": uid, "token": token, "new_password": "Baru-98765-qwe"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Baru-98765-qwe"))
        # kode yang sama tidak bisa dipakai dua kali
        again = self.client.post(
            reverse("api_auth:password-reset-confirm"),
            {"uid": uid, "token": token, "new_password": "Lain-98765-qwe"},
            format="json",
        )
        self.assertEqual(again.status_code, 400)

    def test_confirm_rejects_bad_code_and_weak_password(self):
        bad = self.client.post(
            reverse("api_auth:password-reset-confirm"),
            {"uid": "xx", "token": "salah", "new_password": "Baru-98765-qwe"},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)
        self.client.post(
            reverse("api_auth:password-reset"), {"email": "budi@example.com"},
            format="json",
        )
        uid, token = self._code_from_mailbox().split(".", 1)
        weak = self.client.post(
            reverse("api_auth:password-reset-confirm"),
            {"uid": uid, "token": token, "new_password": "123"},
            format="json",
        )
        self.assertEqual(weak.status_code, 400)
        self.assertIn("new_password", weak.data)


class GoogleLoginAPITest(APITestCase):
    URL_NAME = "api_auth:google"

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _post(self, info=None, error=None):
        from unittest import mock
        patcher = mock.patch(
            "main.api_views.verify_google_id_token",
            side_effect=error, return_value=info,
        )
        with patcher:
            return self.client.post(
                reverse(self.URL_NAME), {"id_token": "tok"}, format="json"
            )

    def test_creates_new_account(self):
        response = self._post({
            "email": "Sari@Gmail.com", "given_name": "Sari", "family_name": "Dewi",
        })
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["created"])
        user = User.objects.get(email="sari@gmail.com")
        self.assertEqual(user.username, "sari")
        self.assertFalse(user.has_usable_password())
        self.assertTrue(self.client.get(reverse("api_auth:me")).data["is_authenticated"])

    def test_existing_email_logs_in_same_account(self):
        existing = User.objects.create_user(
            username="budi", email="budi@gmail.com", password="Pass-12345-xyz"
        )
        response = self._post({"email": "budi@gmail.com"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["created"])
        self.assertEqual(response.data["user"]["id"], existing.pk)
        self.assertEqual(User.objects.count(), 1)

    def test_username_taken_gets_suffix(self):
        User.objects.create_user(username="sari", password="Pass-12345-xyz")
        self._post({"email": "sari@gmail.com"})
        self.assertTrue(User.objects.filter(username="sari1").exists())

    def test_invalid_token(self):
        self.assertEqual(self._post(error=ValueError("x")).status_code, 400)

    def test_google_unreachable(self):
        from main.google_auth import GoogleUnreachable
        self.assertEqual(self._post(error=GoogleUnreachable("x")).status_code, 503)

    def test_inactive_account_blocked(self):
        User.objects.create_user(
            username="budi", email="budi@gmail.com", password="x", is_active=False
        )
        self.assertEqual(self._post({"email": "budi@gmail.com"}).status_code, 403)

    def test_missing_token(self):
        response = self.client.post(reverse(self.URL_NAME), {}, format="json")
        self.assertEqual(response.status_code, 400)
