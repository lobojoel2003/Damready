from django.conf import settings

from damready.version import get_build_info


def damready(request):
    return {
        "build_info": get_build_info(),
        "basemap_url": settings.DAMREADY_BASEMAP_URL,
        "basemap_attribution": settings.DAMREADY_BASEMAP_ATTRIBUTION,
        "basemap_max_zoom": settings.DAMREADY_BASEMAP_MAX_ZOOM,
    }
