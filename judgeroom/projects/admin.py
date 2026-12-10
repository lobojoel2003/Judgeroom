from django.contrib import admin

from .models import Project, Student


class StudentInline(admin.TabularInline):
    model = Student
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ["code", "title", "fair", "category", "school", "status", "advances"]
    list_filter = ["fair", "status", "category", "advances"]
    search_fields = ["title", "students__last_name", "school__name"]
    autocomplete_fields = ["owner"]
    raw_id_fields = ["school"]
    inlines = [StudentInline]
    readonly_fields = ["number", "created_at", "updated_at"]
