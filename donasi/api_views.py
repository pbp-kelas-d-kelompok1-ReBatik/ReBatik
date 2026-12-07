
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.db.models import Q

from .models import DonasiKain
from .forms import DonasiKainForm


def serialize_donasi(donation):
    return {
        "id": donation.id,
        "item_name": donation.item_name,
        "donation_type": donation.donation_type,
        "donation_type_display": donation.get_donation_type_display(),
        "clothing_category": donation.clothing_category,
        "quantity": donation.quantity,
        "condition": donation.condition,
        "condition_display": donation.get_condition_display(),
        "description": donation.description,
        "city": donation.city,
        "donation_method": donation.donation_method,
        "pickup_date": (
            donation.pickup_date.isoformat()
            if donation.pickup_date else None
        ),
        "photo": donation.photo.url if donation.photo else None,
        "status": donation.status,
        "status_display": donation.get_status_display(),
        "created_at": donation.created_at.isoformat(),
    }


@require_http_methods(["GET", "POST"])
def donation_list_create(request):

    if not request.user.is_authenticated:
        return JsonResponse(
            {"message": "Silakan login terlebih dahulu."},
            status=401,
        )

    if request.method == "GET":

        donations = DonasiKain.objects.filter(
            user=request.user
        ).order_by("-created_at")

        query = request.GET.get("q", "").strip()[:100]

        if query:
            donations = donations.filter(
                Q(item_name__icontains=query)
                | Q(city__icontains=query)
                | Q(description__icontains=query)
                | Q(donation_type__icontains=query)
                | Q(clothing_category__icontains=query)
            )

        return JsonResponse(
            [serialize_donasi(item) for item in donations],
            safe=False,
        )

    form = DonasiKainForm(
        request.POST,
        request.FILES,
    )

    if not form.is_valid():
        return JsonResponse(
            {
                "message": "Data donasi belum valid.",
                "errors": form.errors.get_json_data(),
            },
            status=400,
        )

    donation = form.save(commit=False)
    donation.user = request.user
    donation.save()

    return JsonResponse(
        {
            "message": "Donasi berhasil diajukan.",
            "donation": serialize_donasi(donation),
        },
        status=201,
    )
