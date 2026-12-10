from django.contrib import admin

from .models import RequiredForm, ReviewEvent


@admin.register(RequiredForm)
class RequiredFormAdmin(admin.ModelAdmin):
    list_display = ["project", "code", "title", "status", "required", "due_on", "reviewed_by"]
    list_filter = ["status", "required", "code", "project__fair"]
    search_fields = ["project__title", "code", "title"]
    raw_id_fields = ["project", "reviewed_by"]


@admin.register(ReviewEvent)
class ReviewEventAdmin(admin.ModelAdmin):
    list_display = ["project", "kind", "form_code", "actor", "created_at"]
    list_filter = ["kind", "project__fair"]
    raw_id_fields = ["project", "actor"]
