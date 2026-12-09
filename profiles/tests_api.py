from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from batik_custom.models import BatikOrder, RecommendedMotif
from donasi.models import DonasiKain
from profiles.models import UserProfile
from rewards.models import PointTransaction
from upcycling.models import UpcyclingRequest


User = get_user_model()

class ProfileAPITests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="profile-member",
            email="profile@example.com",
            password="test-password",
        )

        self.other_user = User.objects.create_user(
            username="other-member",
            email="other@example.com",
            password="test-password",
        )

        self.client.force_login(self.user)

    def create_donation(self, user, item_name):
        return DonasiKain.objects.create(
            user=user,
            donor_name=user.username,
            whatsapp="081234567890",
            email=f"{user.username}@example.com",
            address="Depok",
            city="Depok",
            item_name=item_name,
            donation_type=DonasiKain.JenisDonasi.KAIN,
            quantity=1,
            condition=DonasiKain.Kondisi.BAIK,
            description="Kain bekas untuk upcycling.",
            donation_method=DonasiKain.MetodeDonasi.KIRIM_SENDIRI,
        )

    def create_donation_transaction(self, user, donation, points):
        return PointTransaction.objects.create(
            user=user,
            kind=PointTransaction.Kind.DONATION,
            points=points,
            weight_kg=Decimal("1.250000"),
            source_reference=f"donation-{donation.pk}",
            donation=donation,
            description="Donasi kain terverifikasi",
        )

    def create_upcycling(self, user):
        return UpcyclingRequest.objects.create(
            user=user,
            fabric=UpcyclingRequest.FabricType.COTTON,
            category="TAS",
            product="TOTE_BAG",
            whatsapp="081234567890",
            status=UpcyclingRequest.Status.COMPLETED,
        )

    def create_custom_order(self, user):
        motif = RecommendedMotif.objects.create(name=f"Motif {user.username}")

        return BatikOrder.objects.create(
            user=user,
            motif=motif,
            product_type="shirt",
            material="Katun Premium",
            recipient_name=user.username,
            phone="081234567890",
            address="Jl. Mawar No. 1",
            province="Jawa Barat",
            city="Depok",
            postal_code="16424",
            payment_method="qris",
        )

    # ==========================================
    #                 PROFILE
    # ==========================================

    def test_profile_can_be_created_and_updated(self):
        url = reverse("profile_api:profile")

        payload = {
            "display_name": "Profil ReBatik",
            "phone_number": "081234567890",
            "address": "Depok",
            "bio": "Senang mendukung upcycling.",
        }

        created = self.client.post(url, payload, format="json")

        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["display_name"], payload["display_name"])
        self.assertEqual(UserProfile.objects.filter(user=self.user).count(), 1)

        updated = self.client.patch(url, {"bio": "Profil sudah diperbarui."}, format="json")

        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["bio"], "Profil sudah diperbarui.")

    # ==========================================
    #             PROFILE OVERVIEW
    # ==========================================

    def test_overview_returns_empty_data_without_profile(self):
        response = self.client.get(reverse("profile_api:profile-overview"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["profile"])

        summary = response.data["summary"]

        self.assertEqual(summary["donation_count"], 0)
        self.assertEqual(summary["upcycling_count"], 0)
        self.assertEqual(summary["completed_upcycling_count"], 0)
        self.assertEqual(summary["available_points"], 0)
        self.assertEqual(summary["lifetime_points"], 0)
        self.assertEqual(summary["order_count"], 0)
        self.assertEqual(Decimal(summary["saved_weight_kg"]), Decimal("0"))

    def test_overview_only_returns_current_users_data(self):
        UserProfile.objects.create(user=self.user, display_name="Member ReBatik")

        own_donation = self.create_donation(self.user, "Kain milik saya")
        other_donation = self.create_donation(self.other_user, "Kain milik orang lain")

        self.create_donation_transaction(self.user, own_donation, 25)
        self.create_donation_transaction(self.other_user, other_donation, 100)
        self.create_upcycling(self.user)
        self.create_upcycling(self.other_user)
        self.create_custom_order(self.user)
        self.create_custom_order(self.other_user)

        response = self.client.get(reverse("profile_api:profile-overview"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["username"], self.user.username)
        self.assertEqual(response.data["user"]["email"], self.user.email)
        self.assertEqual(response.data["profile"]["display_name"], "Member ReBatik")

        summary = response.data["summary"]

        self.assertEqual(summary["donation_count"], 1)
        self.assertEqual(summary["upcycling_count"], 1)
        self.assertEqual(summary["completed_upcycling_count"], 1)
        self.assertEqual(summary["available_points"], 25)
        self.assertEqual(summary["lifetime_points"], 25)
        self.assertEqual(summary["order_count"], 1)
        self.assertEqual(Decimal(summary["saved_weight_kg"]), Decimal("1.250000"))
        self.assertEqual(response.data["recent_donations"][0]["item_name"], "Kain milik saya")
        self.assertEqual(len(response.data["recent_upcycling"]), 1)
        self.assertEqual(len(response.data["recent_transactions"]), 1)
        self.assertEqual(response.data["recent_custom_orders"][0]["motif_name"], f"Motif {self.user.username}")

    # ==========================================
    #             PROFILE SETTINGS
    # ==========================================

    def test_settings_can_be_read_and_updated(self):
        url = reverse("profile_api:profile-settings")

        initial = self.client.get(url)

        self.assertEqual(initial.status_code, status.HTTP_200_OK)

        self.assertIn("order_notifications", initial.data)
        self.assertIn("activity_notifications", initial.data)
        self.assertIn("promotional_notifications", initial.data)
        self.assertIn("email_notifications", initial.data)

        updated = self.client.patch(
            url,
            {
                "activity_notifications": False,
                "email_notifications": True,
            },
            format="json",
        )

        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertFalse(updated.data["activity_notifications"])
        self.assertTrue(updated.data["email_notifications"])

    # ==========================================
    # AUTHENTICATION
    # ==========================================

    def test_profile_endpoints_require_login(self):
        anonymous_client = APIClient()

        urls = [
            reverse("profile_api:profile"),
            reverse("profile_api:profile-overview"),
            reverse("profile_api:profile-settings"),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = anonymous_client.get(url)

                self.assertIn(
                    response.status_code,
                    (
                        status.HTTP_401_UNAUTHORIZED,
                        status.HTTP_403_FORBIDDEN,
                    ),
                )

    def test_profile_write_requires_csrf(self):
        csrf_client = APIClient(enforce_csrf_checks=True)

        csrf_client.force_login(self.user)

        url = reverse("profile_api:profile")

        payload = {
            "display_name": "Profil ReBatik",
        }

        rejected = csrf_client.post(
            url,
            payload,
            format="json",
        )

        self.assertEqual(rejected.status_code, status.HTTP_403_FORBIDDEN)

        csrf_response = csrf_client.get(reverse("api_auth:csrf"))

        csrf_token = csrf_response.json()["csrfToken"]

        accepted = csrf_client.post(
            url,
            payload,
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)
