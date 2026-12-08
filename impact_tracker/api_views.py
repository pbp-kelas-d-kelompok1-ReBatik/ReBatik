
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import services


@require_GET
def impact_summary(request):
    """
    API ringkasan Impact Tracker.

    Statistik komunitas bersifat publik.
    Statistik personal hanya tersedia untuk pengguna login.
    Tidak mengirim data pribadi donatur.
    """

    period = request.GET.get(
        "period",
        services.DEFAULT_PERIOD,
    )

    if period not in services.PERIOD_CHOICES:
        period = services.DEFAULT_PERIOD

    donation_stats = services.get_donation_stats()
    upcycling_stats = services.get_upcycling_stats()

    chart = services.get_monthly_chart(period)

    journeys = services.get_journeys(
        donation_stats,
        upcycling_stats,
    )

    recent_activity = services.get_recent_activity()

    personal = None

    if request.user.is_authenticated:
        personal = services.get_personal_stats(
            request.user
        )

    return JsonResponse({
        "community": {
            "donations": {
                "submissions": donation_stats["submissions"],
                "items_recorded": donation_stats["items_recorded"],
                "items_completed": donation_stats["items_completed"],
                "unique_donors": donation_stats["unique_donors"],
                "status_counts": donation_stats["status_counts"],
            },
            "upcycling": {
                "requests": upcycling_stats["requests"],
                "participants": upcycling_stats["participants"],
                "items_completed": upcycling_stats["items_completed"],
                "pending": upcycling_stats["pending"],
                "processing": upcycling_stats["processing"],
                "completed": upcycling_stats["completed"],
            },
        },
        "personal": personal,
        "journeys": journeys,
        "chart": {
            "period": period,
            "total": chart["total"],
            "peak": chart.get("peak", 0),
            "has_data": chart["has_data"],
            "bars": chart["bars"],
        },
        "period_options": services.get_period_options(period),
        "recent_activity": [
            {
                "kind": item["kind"],
                "kind_label": item["kind_label"],
                "title": item["title"],
                "quantity": item["quantity"],
                "status": item["status"],
                "status_label": item["status_label"],
                "done": item["done"],
                "date_text": item["date_text"],
            }
            for item in recent_activity
        ],
    })
