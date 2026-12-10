from __future__ import annotations

from django import forms
from django.forms import modelformset_factory

from judgeroom.rules.engine import available_seasons

from .models import Category, Fair, StaffRole

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class FairForm(forms.ModelForm):
    class Meta:
        model = Fair
        fields = [
            "name", "slug", "level", "season", "tagline", "location", "contact_email",
            "registration_deadline", "paperwork_deadline", "fair_date", "next_fair_name",
            "affiliated",
        ]  # fmt: skip
        widgets = {
            "registration_deadline": DATE,
            "paperwork_deadline": DATE,
            "fair_date": DATE,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        seasons = available_seasons()
        self.fields["season"] = forms.ChoiceField(
            choices=[(s, s) for s in seasons],
            initial=seasons[0] if seasons else None,
            help_text="Forms rules file from judgeroom/rules/data.",
        )

    def clean(self):
        cleaned = super().clean()
        reg, paper, day = (
            cleaned.get("registration_deadline"),
            cleaned.get("paperwork_deadline"),
            cleaned.get("fair_date"),
        )
        if reg and day and reg > day:
            self.add_error("registration_deadline", "Registration must close before the fair.")
        if paper and day and paper > day:
            self.add_error("paperwork_deadline", "Forms must be due before the fair.")
        return cleaned


class CreateFairForm(FairForm):
    load_defaults = forms.BooleanField(
        required=False,
        initial=True,
        label="Start with the standard categories and rubric",
    )


class FairSettingsForm(FairForm):
    class Meta(FairForm.Meta):
        fields = [*FairForm.Meta.fields, "judges_per_project", "max_projects_per_judge",
                  "advance_per_category", "max_team_size", "registration_open", "judging_open",
                  "allow_unassigned_scoring", "results_published"]  # fmt: skip


CategoryFormSet = modelformset_factory(
    Category,
    fields=["code", "name", "description", "order"],
    extra=2,
    can_delete=True,
    widgets={"description": forms.TextInput()},
)


class StaffInviteForm(forms.Form):
    email = forms.EmailField()
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    role = forms.ChoiceField(choices=StaffRole.Role.choices)
