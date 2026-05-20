from .models import BusinessSettings


def business_settings(request):
    """Inject the single BusinessSettings instance (if any) into templates as `business`."""
    try:
        bs = BusinessSettings.objects.first()
    except Exception:
        bs = None
    return {'business': bs}
