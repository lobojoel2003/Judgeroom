from django.contrib import admin

from .models import Assignment, Criterion, CriterionScore, Judge, Rubric, Score


class CriterionInline(admin.TabularInline):
    model = Criterion
    extra = 0


@admin.register(Rubric)
class RubricAdmin(admin.ModelAdmin):
    list_display = ["name", "fair", "is_default"]
    list_filter = ["fair"]
    filter_horizontal = ["categories"]
    inlines = [CriterionInline]


@admin.register(Judge)
class JudgeAdmin(admin.ModelAdmin):
    list_display = ["name", "fair", "organization", "school"]
    list_filter = ["fair", "categories"]
    search_fields = ["user__email", "user__last_name", "organization"]
    autocomplete_fields = ["user"]
    raw_id_fields = ["school"]
    filter_horizontal = ["categories", "declared_conflicts"]


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ["judge", "project", "automatic", "created_at"]
    list_filter = ["judge__fair", "automatic"]
    raw_id_fields = ["judge", "project"]


class CriterionScoreInline(admin.TabularInline):
    model = CriterionScore
    extra = 0


@admin.register(Score)
class ScoreAdmin(admin.ModelAdmin):
    list_display = ["project", "judge", "total", "max_total", "updated_at"]
    list_filter = ["project__fair"]
    raw_id_fields = ["judge", "project"]
    inlines = [CriterionScoreInline]
