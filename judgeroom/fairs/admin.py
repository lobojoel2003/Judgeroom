from django.contrib import admin

from .models import Category, Fair, School, StaffRole


class CategoryInline(admin.TabularInline):
    model = Category
    extra = 0


class StaffInline(admin.TabularInline):
    model = StaffRole
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Fair)
class FairAdmin(admin.ModelAdmin):
    list_display = ["name", "level", "season", "fair_date", "affiliated", "judging_open"]
    list_filter = ["level", "season", "affiliated"]
    search_fields = ["name", "slug", "location"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [CategoryInline, StaffInline]


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "region"]
    search_fields = ["name", "city"]


@admin.register(StaffRole)
class StaffRoleAdmin(admin.ModelAdmin):
    list_display = ["user", "fair", "role", "created_at"]
    list_filter = ["role", "fair"]
    autocomplete_fields = ["user"]
