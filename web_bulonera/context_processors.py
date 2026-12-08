from django.conf import settings
from django.core.cache import cache
from .models import SiteTheme
from tracking.services import TrackingPayloadService

from datetime import date, timedelta

def meta_settings(request):
    """
    Inyecta configuraciones globales en todos los templates.
    """
    # Solo inyectar rating si hay datos verificados en la cache de Redis (cero riesgo de penalización)
    google_data = cache.get('google_places_reviews_data')
    is_valid = isinstance(google_data, dict)
    rating = google_data.get('rating') if is_valid else None
    reviews_count = google_data.get('total') if is_valid else None

    # POR QUÉ: Sincronizar external_id entre Pixel (browser) y CAPI (servidor)
    # para maximizar el Event Match Quality en Meta Events Manager.
    ba_external_id = ''
    if getattr(settings, 'META_PIXEL_ENABLED', False):
        if hasattr(request, 'user') and request.user.is_authenticated:
            ba_external_id = TrackingPayloadService.hash_value(str(request.user.id))
        elif hasattr(request, 'session') and getattr(request.session, 'session_key', None):
            ba_external_id = TrackingPayloadService.hash_value(str(request.session.session_key))

    site_url = getattr(settings, 'SITE_URL', '').rstrip('/')
    default_canonical_url = (
        f"{site_url}{request.path}"
        if site_url
        else f"{request.scheme}://{request.get_host()}{request.path}"
    )

    return {
        'META_PIXEL_ENABLED': getattr(settings, 'META_PIXEL_ENABLED', False),
        'META_PIXEL_ID': getattr(settings, 'META_PIXEL_ID', ''),
        'ba_external_id': ba_external_id,
        'SITE_URL': getattr(settings, 'SITE_URL', ''),
        'default_canonical_url': default_canonical_url,
        'CURRENCY': getattr(settings, 'CURRENCY', 'USD'),
        'WHATSAPP_NUMBER': getattr(settings, 'WHATSAPP_NUMBER', ''),
        'EMAIL_TO_SEND_MESSAGES': getattr(settings, 'EMAIL_TO_SEND_MESSAGES', ''),
        'CONTACT_EMAIL': getattr(settings, 'CONTACT_EMAIL', ''),
        'INDEXNOW_API_KEY': getattr(settings, 'INDEXNOW_API_KEY', ''),
        'DEBUG': settings.DEBUG,
        'GOOGLE_MAPS_EMBED_KEY': getattr(settings, 'GOOGLE_MAPS_EMBED_KEY', ''),
        'GOOGLE_PLACE_ID': getattr(settings, 'GOOGLE_PLACE_ID', ''),
        
        # Variables dinámicas seguras
        'GOOGLE_BUSINESS_RATING': rating,
        'GOOGLE_BUSINESS_REVIEWS_COUNT': reviews_count,
        'PRICE_VALID_FROM': date.today().isoformat(),
        'PRICE_VALID_UNTIL': (date.today() + timedelta(days=30)).isoformat()
    }
def site_theme(request):
    """
    Inyecta el tema activo en TODOS los templates.
    Cache de 1 hora para evitar queries constantes.
    """
    theme = cache.get('site_theme_active')
    if theme is None:
        theme = SiteTheme.objects.first()
        if theme is None:
            return {'site_theme': SiteTheme()}  # usa defaults sin guardar y sin cachear
        cache.set('site_theme_active', theme, timeout=3600)
    return {'site_theme': theme}


def business_hours(request):
    """
    Inyecta los horarios comerciales activos en todos los templates.
    """
    from .business_hours import get_business_hours_data
    return {
        'business_hours': get_business_hours_data()
    }
