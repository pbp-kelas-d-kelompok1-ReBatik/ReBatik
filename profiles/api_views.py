from decimal import Decimal
from django.db.models import Sum
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from profiles.models import UserProfile, UserSettings
from profiles.serializers import (
    UserProfileSerializer,
    UserSettingsSerializer,
    ProfileOverviewSerializer,
)
from batik_custom.models import BatikOrder
from donasi.models import DonasiKain
from profiles.utils import get_user_role
from rewards.models import PointTransaction
from rewards.services import (
    get_available_points,
    get_lifetime_points,
)
from upcycling.models import UpcyclingRequest


# ==========================================
# PROFILE API
# ==========================================

@api_view(["GET", "POST", "PATCH"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def profile(request):

    user_profile = UserProfile.objects.filter(
        user=request.user
    ).first()

    # GET: View profile
    if request.method == "GET":

        if user_profile is None:
            return Response(
                {"detail": "Profil belum dibuat."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = UserProfileSerializer(
            user_profile,
            context={"request": request},
        )

        return Response(serializer.data)

    # POST: Create profile
    if request.method == "POST":

        if user_profile is not None:
            return Response(
                {"detail": "Profil sudah tersedia."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = UserProfileSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

    # PATCH: Edit profile
    if request.method == "PATCH":

        if user_profile is None:
            return Response(
                {"detail": "Profil belum dibuat."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = UserProfileSerializer(
            user_profile,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data)


# ==========================================
# PROFILE SETTINGS API
# ==========================================

@api_view(["GET", "PATCH"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def profile_settings(request):

    preferences, _ = UserSettings.objects.get_or_create(
        user=request.user
    )

    # GET: View settings
    if request.method == "GET":

        serializer = UserSettingsSerializer(
            preferences
        )

        return Response(serializer.data)

    # PATCH: Edit settings
    if request.method == "PATCH":

        serializer = UserSettingsSerializer(
            preferences,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data)


# ==========================================
# PROFILE OVERVIEW API
# ==========================================

@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def profile_overview(request):

    user = request.user

    profile_data = UserProfile.objects.filter(user=user).first()

    donations = DonasiKain.objects.filter(user=user)

    upcycling_requests = UpcyclingRequest.objects.filter(user=user)

    transactions = PointTransaction.objects.filter(user=user)

    donation_transactions = transactions.filter(kind=PointTransaction.Kind.DONATION)

    saved_weight_kg = donation_transactions.aggregate(total=Sum("weight_kg"))["total"] or Decimal("0")

    orders = BatikOrder.objects.filter(user=user).select_related(
        "motif",
        "palette",
        "design_option",
    )

    overview = {
        "user": {
            "id": user.pk,
            "username": user.username,
            "email": user.email or "",
            "role": get_user_role(user),
        },

        "profile": profile_data,

        "summary": {
            "donation_count": donations.count(),

            "upcycling_count": upcycling_requests.count(),

            "completed_upcycling_count": (upcycling_requests.filter(status=UpcyclingRequest.Status.COMPLETED).count()),

            "saved_weight_kg": saved_weight_kg,

            "available_points": get_available_points(user),

            "lifetime_points": get_lifetime_points(user),

            "order_count": orders.count(),
        },
        "recent_donations": donations.order_by("-created_at")[:3],

        "recent_upcycling": upcycling_requests.order_by("-created_at")[:3],

        "recent_transactions": transactions.order_by("-created_at", "-pk")[:5],

        "recent_custom_orders": orders.order_by("-created_at")[:3],
    }

    serializer = ProfileOverviewSerializer(
        instance=overview,
        context={"request": request},
    )

    return Response(serializer.data)