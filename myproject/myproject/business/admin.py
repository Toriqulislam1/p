from django.contrib import admin
from .models import BusinessSettings


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'email', 'phone', 'updated_at')

    def has_add_permission(self, request):
        # allow adding only if no instance exists (singleton-like)
        try:
            return not BusinessSettings.objects.exists()
        except Exception:
            # If the table doesn't exist yet (migrations not applied), allow access
            return True
