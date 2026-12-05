"""Endpoint autentikasi untuk aplikasi mobile (Flutter).

Aplikasi mobile memakai session Django yang sama dengan website, jadi seluruh
endpoint tulis tetap dilindungi CSRF (SessionAuthentication). Alurnya:
GET csrf/ -> POST login/ -> kirim cookie sessionid + header X-CSRFToken.
"""
import logging
import re

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import ProtectedError
from django.core.validators import validate_email
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes, throttle_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from main.forms import SignUpForm
from main.google_auth import GoogleUnreachable, verify_google_id_token
from main.serializers import NotificationSerializer
from main.views import create_notification
from profiles.utils import get_user_role

User = get_user_model()
logger = logging.getLogger(__name__)


def _user_payload(user):
    return {
        "id": user.pk,
        "username": user.username,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "role": get_user_role(user),
    }


def _authenticate_identifier(request, identifier, password):
    """Login dengan username, atau dengan email (dipakai aplikasi mobile).

    Website tetap memakai username saja. Email dicari tanpa membedakan huruf
    besar/kecil; bila ada beberapa akun dengan email sama, dicoba satu per satu.
    """
    user = authenticate(request, username=identifier, password=password)
    if user is None and "@" in identifier:
        for candidate in User.objects.filter(email__iexact=identifier, is_active=True):
            user = authenticate(
                request, username=candidate.get_username(), password=password
            )
            if user is not None:
                break
    return user


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def csrf(request):
    """Membuat cookie csrftoken dan mengembalikan nilainya."""
    return Response({"csrfToken": get_token(request._request)})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login_api(request):
    username = str(request.data.get("username", "")).strip()
    password = str(request.data.get("password", ""))
    if not username or not password:
        return Response(
            {"detail": "Username dan password wajib diisi."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user = _authenticate_identifier(request._request, username, password)
    if user is None or not user.is_active:
        return Response(
            {"detail": "Username atau password salah."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    login(request._request, user)
    create_notification(
        user, "Login berhasil",
        f"Kamu berhasil login pada {timezone.localtime().strftime('%d %B %Y pukul %H:%M WIB')}.",
        "login",
    )
    # login() merotasi token CSRF; kirim yang baru ke klien.
    return Response({"user": _user_payload(user), "csrfToken": get_token(request._request)})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def register_api(request):
    form = SignUpForm({
        "username": request.data.get("username", ""),
        "password1": request.data.get("password1", ""),
        "password2": request.data.get("password2", ""),
    })
    errors = {}
    if not form.is_valid():
        errors = {
            field: [item["message"] for item in items]
            for field, items in form.errors.get_json_data().items()
        }

    # Email hanya diminta aplikasi mobile (untuk login email dan lupa password);
    # form web tidak memakainya, jadi di API tetap opsional.
    email = str(request.data.get("email", "")).strip().lower()
    if email:
        try:
            validate_email(email)
        except DjangoValidationError:
            errors["email"] = ["Format email tidak valid."]
        else:
            if User.objects.filter(email__iexact=email).exists():
                errors["email"] = ["Email sudah dipakai."]
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)

    user = form.save()
    if email:
        user.email = email
        user.save(update_fields=["email"])
    login(request._request, user)
    create_notification(
        user, "Selamat datang di ReBatik!",
        "Akunmu berhasil dibuat. Selamat menjelajahi ReBatik.", "register",
    )
    return Response(
        {"user": _user_payload(user), "csrfToken": get_token(request._request)},
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def logout_api(request):
    create_notification(
        request.user, "Logout berhasil",
        f"Kamu telah logout pada {timezone.localtime().strftime('%d %B %Y pukul %H:%M WIB')}.",
        "logout",
    )
    logout(request._request)
    return Response({"csrfToken": get_token(request._request)})


@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def me(request):
    if not request.user.is_authenticated:
        return Response({"is_authenticated": False, "user": None})
    return Response({"is_authenticated": True, "user": _user_payload(request.user)})


# ---------------------------------------------------------------------------
# Lupa password lewat email (kode "<uid>.<token>", dipakai di aplikasi mobile)
# ---------------------------------------------------------------------------
class PasswordResetThrottle(AnonRateThrottle):
    rate = "20/hour"


class GoogleLoginThrottle(AnonRateThrottle):
    rate = "60/hour"


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def password_reset_api(request):
    """Kirim kode atur ulang password ke email.

    Respons SELALU 200 dengan pesan yang sama, terdaftar atau tidak, supaya
    endpoint ini tidak bisa dipakai menebak email yang terdaftar. Kegagalan
    kirim email hanya dicatat di log server.
    """
    email = str(request.data.get("email", "")).strip()
    try:
        validate_email(email)
    except DjangoValidationError:
        return Response(
            {"detail": "Format email tidak valid."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    for user in User.objects.filter(email__iexact=email, is_active=True):
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        code = f"{uid}.{default_token_generator.make_token(user)}"
        try:
            send_mail(
                subject="Kode atur ulang password ReBatik",
                message=(
                    f"Halo {user.first_name or user.username},\n\n"
                    "Kami menerima permintaan untuk mengatur ulang password "
                    "akun ReBatik-mu.\n"
                    "Salin kode berikut ke aplikasi ReBatik (berlaku 1 jam):\n\n"
                    f"{code}\n\n"
                    "Jika bukan kamu yang meminta, abaikan email ini."
                ),
                from_email=None,  # memakai DEFAULT_FROM_EMAIL
                recipient_list=[user.email],
            )
        except Exception:
            logger.exception("Gagal mengirim email reset password")

    return Response(
        {"detail": "Jika email terdaftar, kode atur ulang sudah dikirim."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def password_reset_confirm_api(request):
    """Ganti password memakai uid + token dari kode di email."""
    uid = str(request.data.get("uid", "")).strip()
    token = str(request.data.get("token", "")).strip()
    new_password = str(request.data.get("new_password", ""))

    # Pesan sengaja sama untuk semua penyebab agar tidak bisa ditebak.
    invalid = Response(
        {"detail": "Kode tidak valid atau sudah kedaluwarsa."},
        status=status.HTTP_400_BAD_REQUEST,
    )
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return invalid
    if not user.is_active or not default_token_generator.check_token(user, token):
        return invalid

    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        return Response(
            {"new_password": list(exc.messages)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user.set_password(new_password)
    user.save(update_fields=["password"])  # kode yang sama otomatis tidak berlaku lagi
    return Response({"detail": "Password diperbarui."}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Masuk dengan Google (ID token dari aplikasi Flutter)
# ---------------------------------------------------------------------------
def _unique_username(base):
    """Username unik dari bagian depan email: alisa@gmail.com -> alisa, alisa1, ..."""
    base = re.sub(r"[^\w.@+-]", "", base)[:140] or "user"
    candidate, n = base, 0
    while User.objects.filter(username__iexact=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([GoogleLoginThrottle])
def google_login_api(request):
    """Tukar ID token Google menjadi sesi login ReBatik.

    Token diverifikasi ke Google. Akun dicocokkan lewat email yang sudah
    terverifikasi, dan dibuat otomatis bila belum ada (``created: true``).
    """
    id_token_value = str(request.data.get("id_token", "")).strip()
    if not id_token_value or len(id_token_value) > 4096:
        return Response(
            {"detail": "Token Google wajib diisi."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not settings.GOOGLE_CLIENT_IDS:
        return Response(
            {"detail": "Login Google belum dikonfigurasi di server."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    try:
        info = verify_google_id_token(id_token_value, settings.GOOGLE_CLIENT_IDS)
    except GoogleUnreachable:
        return Response(
            {"detail": "Server tidak dapat menghubungi Google untuk memverifikasi token."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except ValueError:
        return Response(
            {"detail": "Token Google tidak valid."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    email = info["email"].lower()
    created = False
    user = User.objects.filter(email__iexact=email).order_by("pk").first()
    if user is None:
        user = User(
            username=_unique_username(email.split("@")[0]),
            email=email,
            first_name=(info.get("given_name") or "")[:150],
            last_name=(info.get("family_name") or "")[:150],
        )
        user.set_unusable_password()  # masuk lewat Google, sampai ia atur password
        user.save()
        created = True
    elif not user.is_active:
        return Response(
            {"detail": "Akun dinonaktifkan."}, status=status.HTTP_403_FORBIDDEN
        )

    login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
    if created:
        create_notification(
            user, "Selamat datang di ReBatik!",
            "Akunmu berhasil dibuat lewat Google. Selamat menjelajahi ReBatik.",
            "register",
        )
    else:
        create_notification(
            user, "Login berhasil",
            f"Kamu berhasil login pada {timezone.localtime().strftime('%d %B %Y pukul %H:%M WIB')}.",
            "login",
        )
    return Response(
        {
            "user": _user_payload(user),
            "csrfToken": get_token(request._request),
            "created": created,
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Hapus akun (layar "Atur Akun" di aplikasi mobile)
# ---------------------------------------------------------------------------
def _anonymize_user(user):
    """Cadangan bila akun tidak bisa dihapus karena masih punya riwayat transaksi.

    Pesanan, permintaan upcycling, dan penukaran reward memakai on_delete=PROTECT
    supaya catatan transaksi tidak hilang. Akun tetap dilepaskan dari identitas
    pemiliknya: username/email dibebaskan (bisa dipakai mendaftar lagi), tidak
    bisa login, dan data pribadinya dihapus.
    """
    user.notifications.all().delete()
    user.favorite_batik_motifs.clear()
    for related in ("profile", "user_settings"):
        obj = getattr(user, related, None) if hasattr(user, related) else None
        if obj is not None:
            obj.delete()
    user.username = f"akun_dihapus_{user.pk}"
    user.email = ""
    user.first_name = ""
    user.last_name = ""
    user.is_active = False
    user.is_staff = False
    user.set_unusable_password()
    user.save()


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def delete_account_api(request):
    """Hapus permanen akun yang sedang login.

    Setelah berhasil, username dan email yang sama bisa dipakai mendaftar lagi.
    Akun superuser tidak bisa dihapus lewat API ini.
    """
    user = request.user
    if user.is_superuser:
        return Response(
            {"detail": "Akun admin tidak bisa dihapus lewat aplikasi."},
            status=status.HTTP_403_FORBIDDEN,
        )

    pk = user.pk
    with transaction.atomic():
        try:
            with transaction.atomic():
                user.delete()
        except ProtectedError:
            # Masih punya riwayat transaksi: lepaskan identitasnya saja.
            _anonymize_user(User.objects.get(pk=pk))
    logout(request._request)
    return Response(
        {"detail": "Akun berhasil dihapus.", "csrfToken": get_token(request._request)},
        status=status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Notifikasi (milik pengguna login)
# ---------------------------------------------------------------------------
@api_view(["GET", "HEAD"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def notification_list(request):
    """Daftar notifikasi terbaru. ``?unread=true`` hanya yang belum dibaca,
    ``?limit=N`` membatasi jumlah (default 30, maksimum 100)."""
    notifications = request.user.notifications.all()
    unread_count = notifications.filter(is_read=False).count()
    if request.query_params.get("unread", "").lower() in ("1", "true", "yes"):
        notifications = notifications.filter(is_read=False)
    try:
        limit = int(request.query_params.get("limit", 30))
    except ValueError:
        limit = 30
    limit = max(1, min(limit, 100))
    serializer = NotificationSerializer(notifications[:limit], many=True)
    return Response({"unread_count": unread_count, "results": serializer.data})


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def notification_read(request, pk):
    notification = get_object_or_404(request.user.notifications, pk=pk)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=["is_read"])
    return Response(NotificationSerializer(notification).data)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def notification_read_all(request):
    updated = request.user.notifications.filter(is_read=False).update(is_read=True)
    return Response({"updated": updated, "unread_count": 0})
