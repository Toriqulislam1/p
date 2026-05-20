from django.contrib import admin
from django.urls import reverse
from django.utils.safestring import mark_safe

from .models import BusinessSettings, BlogPost


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'email', 'phone', 'updated_at', 'action')
    actions = None

    def has_add_permission(self, request):
        # allow adding only if no instance exists (singleton-like)
        try:
            return not BusinessSettings.objects.exists()
        except Exception:
            # If the table doesn't exist yet (migrations not applied), allow access
            return True

    def has_delete_permission(self, request, obj=None):
        # Prevent deletion of BusinessSettings via the admin
        return False

    def action(self, obj):
        """Return an Edit button linking to the admin change view for the object."""
        if obj is None:
            return ''
        app_label = obj._meta.app_label
        model_name = obj._meta.model_name
        url = reverse(f'admin:{app_label}_{model_name}_change', args=(obj.pk,))
        return mark_safe(f'<a class="btn btn-sm btn-primary" href="{url}">Edit</a>')

    action.short_description = 'Action'


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'subtitle', 'is_published', 'created_at', 'updated_at', 'action')
    list_filter = ('is_published', 'created_at')
    search_fields = ('title', 'subtitle', 'description')

    def action(self, obj):
        if obj is None:
            return ''
        app_label = obj._meta.app_label
        model_name = obj._meta.model_name
        url = reverse(f'admin:{app_label}_{model_name}_change', args=(obj.pk,))
        return mark_safe(f'<a class="btn btn-sm btn-primary" href="{url}">Edit</a>')

    action.short_description = 'Action'
