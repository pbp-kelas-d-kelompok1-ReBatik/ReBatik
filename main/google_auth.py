import logging

from google.auth.exceptions import TransportError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

logger = logging.getLogger(__name__)

# Toleransi selisih jam server dengan Google (detik). Tanpa ini, jam server yang
# tertinggal beberapa detik membuat token yang sah ditolak ("Token used too early").
CLOCK_SKEW_SECONDS = 10


class GoogleUnreachable(Exception):
    """Server tidak bisa menghubungi Google untuk mengambil sertifikat verifikasi."""


def verify_google_id_token(token, allowed_audiences):
    """
    Verifikasi ID token Google dan kembalikan isinya (email, nama, dll.).

    verify_oauth2_token memeriksa tanda tangan Google, masa berlaku, dan penerbit.
    Audience diperiksa manual di sini supaya bisa menerima beberapa Client ID.
    Melempar ValueError jika token tidak valid, atau GoogleUnreachable jika
    server tidak bisa menjangkau Google (mis. akses keluar diblokir).
    """
    try:
        info = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            clock_skew_in_seconds=CLOCK_SKEW_SECONDS,
        )
    except TransportError as exc:
        logger.error("Tidak bisa menghubungi Google untuk verifikasi token: %s", exc)
        raise GoogleUnreachable(str(exc)) from exc
    except ValueError as exc:
        logger.warning("ID token Google ditolak: %s", exc)
        raise
    if info.get("aud") not in allowed_audiences:
        logger.warning(
            "Audience token Google %r tidak ada di GOOGLE_CLIENT_IDS", info.get("aud")
        )
        raise ValueError("Token Google bukan untuk aplikasi ini.")
    if not info.get("email") or not info.get("email_verified"):
        raise ValueError("Email Google belum terverifikasi.")
    return info
