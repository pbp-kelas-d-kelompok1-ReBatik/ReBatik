
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve

urlpatterns = [
    # Website Django
    path('admin/', admin.site.urls),
    path('', include('main.urls')),
    path('batik_story/', include('batik_story.urls')),
    path('marketplace/', include('marketplace.urls')),
    path('rewards/', include('rewards.urls')),
    path('upcycling/', include('upcycling.urls')),
    path('donasi/', include('donasi.urls')),
    path('batik_custom/', include('batik_custom.urls')),
    path('impact-tracker/', include('impact_tracker.urls')),
    path('impact-tracker/', include('impact_tracker.urls')),
    path('api/v1/impact-tracker/',include('impact_tracker.api_urls'),),
    path('profile/', include('profiles.urls')),
    path('landing/', include('landing.urls')),

    # API untuk aplikasi Flutter
    path('api/v1/upcycling/', include('upcycling.api_urls')),
    path('api/v1/auth/', include('main.api_urls')),
    path('api/v1/rewards/', include('rewards.api_urls')),
    path('api/v1/batik-story/', include('batik_story.api_urls')),
    path('api/v1/batik-custom/', include('batik_custom.api_urls')),
    path('api/v1/marketplace/', include('marketplace.api_urls')),
    path('api/v1/profile/', include('profiles.api_urls')),
    path('api/v1/donasi/', include('donasi.api_urls')),
    path('api-auth/', include('rest_framework.urls')),

    # Serve uploaded media files on PWS
    re_path(
        r'^media/(?P<path>.*)$',
        serve,
        {'document_root': settings.MEDIA_ROOT},
    ),
]
