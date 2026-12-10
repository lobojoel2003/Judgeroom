from __future__ import annotations

import csv
import io

from django import forms
from django.forms import inlineformset_factory

from judgeroom.fairs.models import School

from .models import Criterion, Judge, Rubric


class JudgeForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    school_name = forms.CharField(
        label="School conflict",
        max_length=200,
        required=False,
        help_text="A school they work at or a child attends. Its projects are blocked.",
        widget=forms.TextInput(attrs={"list": "school-list", "autocomplete": "off"}),
    )
    school_city = forms.CharField(max_length=120, required=False, label="School city")

    class Meta:
        model = Judge
        fields = ["organization", "categories", "declared_conflicts", "notes"]
        widgets = {
            "categories": forms.CheckboxSelectMultiple,
            "notes": forms.Textarea(attrs={"rows": 2}),
            "declared_conflicts": forms.SelectMultiple(attrs={"size": 6}),
        }

    def __init__(self, *args, fair, **kwargs):
        super().__init__(*args, **kwargs)
        self.fair = fair
        self.fields["categories"].queryset = fair.categories.all()
        self.fields["declared_conflicts"].queryset = fair.projects.exclude(
            status="withdrawn"
        ).select_related("category")
        self.fields["declared_conflicts"].label_from_instance = lambda p: f"{p.code} {p.title}"
        self.fields["declared_conflicts"].required = False
        if self.instance.pk:
            user = self.instance.user
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
            self.fields["email"].initial = user.email
            self.fields["email"].disabled = True
            if self.instance.school_id:
                self.fields["school_name"].initial = self.instance.school.name
                self.fields["school_city"].initial = self.instance.school.city
        else:
            del self.fields["declared_conflicts"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if (
            not self.instance.pk
            and Judge.objects.filter(fair=self.fair, user__email__iexact=email).exists()
        ):
            raise forms.ValidationError("This person is already a judge at this fair.")
        return email

    def school(self):
        name = (self.cleaned_data.get("school_name") or "").strip()
        if not name:
            return None
        city = (self.cleaned_data.get("school_city") or "").strip()
        school = School.objects.filter(name__iexact=name, city__iexact=city).first()
        return school or School.objects.create(name=name, city=city)


class JudgeImportForm(forms.Form):
    file = forms.FileField(
        help_text=(
            "CSV with columns first_name, last_name, email, organization, school, "
            "school_city, categories (codes separated by spaces or semicolons)."
        )
    )

    def rows(self) -> list[dict[str, str]]:
        raw = self.cleaned_data["file"].read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or "email" not in [f.strip().lower() for f in reader.fieldnames]:
            raise forms.ValidationError("The CSV needs at least an 'email' column.")
        return [
            {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader
        ]


class RubricForm(forms.ModelForm):
    class Meta:
        model = Rubric
        fields = ["name"]


CriterionFormSet = inlineformset_factory(
    Rubric,
    Criterion,
    fields=["name", "description", "max_points", "order"],
    extra=1,
    can_delete=True,
    widgets={"description": forms.TextInput()},
)
