from django.utils.html import strip_tags
from rest_framework import serializers

from config.api_utils import absolute_image_url
from profiles.models import UserProfile, UserSettings
from profiles.utils import get_user_role
from batik_custom.models import BatikOrder
from donasi.models import DonasiKain
from rewards.models import PointTransaction
from upcycling.models import UpcyclingRequest


class UserProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(
        source="user.username",
        read_only=True,
    )

    role = serializers.SerializerMethodField()

    avatar = serializers.ImageField(
        write_only=True,
        required=False,
        allow_null=True,
    )

    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile

        fields = [
            "id",
            "username",
            "role",
            "display_name",
            "phone_number",
            "address",
            "bio",
            "avatar",
            "avatar_url",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "username",
            "role",
            "avatar_url",
            "created_at",
            "updated_at",
        ]

    def validate_display_name(self, value):
        value = strip_tags(value).strip()

        if not value:
            raise serializers.ValidationError(
                "Nama tampilan tidak boleh kosong."
            )

        return value

    def validate_phone_number(self, value):
        return strip_tags(value).strip()

    def validate_address(self, value):
        return strip_tags(value).strip()

    def validate_bio(self, value):
        return strip_tags(value).strip()

    def validate_avatar(self, value):
        if value and value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Ukuran foto profil maksimal 5 MB."
            )

        return value

    def get_role(self, obj):
        return get_user_role(obj.user)

    def get_avatar_url(self, obj):
        return absolute_image_url(
            self.context.get("request"),
            obj.avatar,
        )


class UserSettingsSerializer(serializers.ModelSerializer):

    class Meta:
        model = UserSettings

        fields = [
            "order_notifications",
            "activity_notifications",
            "promotional_notifications",
            "email_notifications",
            "updated_at",
        ]

        read_only_fields = [
            "updated_at",
        ]

class ProfileUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField(allow_blank=True)
    role = serializers.CharField()


class ProfileSummarySerializer(serializers.Serializer):
    donation_count = serializers.IntegerField()
    upcycling_count = serializers.IntegerField()
    completed_upcycling_count = serializers.IntegerField()

    saved_weight_kg = serializers.DecimalField(max_digits=20, decimal_places=6)

    available_points = serializers.IntegerField()
    lifetime_points = serializers.IntegerField()
    order_count = serializers.IntegerField()


class ProfileDonationItemSerializer(serializers.ModelSerializer):
    donation_type_display = serializers.CharField(source="get_donation_type_display", read_only=True)

    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = DonasiKain

        fields = [
            "id",
            "item_name",
            "donation_type",
            "donation_type_display",
            "quantity",
            "status",
            "status_display",
            "verified_weight_kg",
            "created_at",
        ]

        read_only_fields = fields


class ProfileUpcyclingItemSerializer(serializers.ModelSerializer):
    product_name = serializers.SerializerMethodField()

    reference_code = serializers.CharField(read_only=True)

    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = UpcyclingRequest

        fields = [
            "id",
            "reference_code",
            "product",
            "product_name",
            "category",
            "quantity",
            "status",
            "status_display",
            "created_at",
        ]

        read_only_fields = fields

    def get_product_name(self, obj):
        return obj.get_product_name()


class ProfilePointTransactionSerializer(serializers.ModelSerializer):

    class Meta:
        model = PointTransaction

        fields = [
            "id",
            "kind",
            "description",
            "points",
            "weight_kg",
            "created_at",
        ]

        read_only_fields = fields


class ProfileCustomOrderSerializer(serializers.ModelSerializer):

    motif_name = serializers.CharField(source="motif.name", read_only=True)
    product_type_display = serializers.CharField(source="get_product_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = BatikOrder

        fields = [
            "id",
            "motif_name",
            "product_type",
            "product_type_display",
            "quantity",
            "status",
            "status_display",
            "total_price",
            "created_at",
        ]

        read_only_fields = fields


class ProfileOverviewSerializer(serializers.Serializer):
    user = ProfileUserSerializer()

    profile = UserProfileSerializer(allow_null=True, required=False)

    summary = ProfileSummarySerializer()
    recent_donations = ProfileDonationItemSerializer(many=True)
    recent_upcycling = ProfileUpcyclingItemSerializer(many=True)
    recent_transactions = ProfilePointTransactionSerializer(many=True)
    recent_custom_orders = ProfileCustomOrderSerializer(many=True)