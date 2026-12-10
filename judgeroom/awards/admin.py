from django.contrib import admin

from .models import Award


@admin.register(Award)
class AwardAdmin(admin.ModelAdmin):
    list_display = ["project", "place", "name", "fair"]
    list_filter = ["fair", "place"]
    raw_id_fields = ["project"]
