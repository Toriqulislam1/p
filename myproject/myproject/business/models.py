from django.db import models


class BusinessSettings(models.Model):
    company_name = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    logo = models.ImageField(upload_to='business/', blank=True, null=True)
    favicon = models.ImageField(upload_to='business/', blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.company_name or "Business Settings"

    class Meta:
        verbose_name = "Business Setting"
        verbose_name_plural = "Business Settings"
