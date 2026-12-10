from __future__ import annotations

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from judgeroom.fairs.models import School

from .models import Project, Student

YES_NO = [("yes", "Yes"), ("no", "No")]


class ProjectBasicsForm(forms.ModelForm):
    school_name = forms.CharField(
        label="School",
        max_length=200,
        widget=forms.TextInput(attrs={"list": "school-list", "autocomplete": "off"}),
    )
    school_city = forms.CharField(label="School city", max_length=120, required=False)

    class Meta:
        model = Project
        fields = [
            "title", "category", "summary", "adult_sponsor_name", "adult_sponsor_email",
            "qualified_scientist_name", "qualified_scientist_email",
        ]  # fmt: skip
        labels = {
            "adult_sponsor_name": "Adult sponsor",
            "adult_sponsor_email": "Adult sponsor email",
            "qualified_scientist_name": "Qualified scientist (if you have one)",
            "qualified_scientist_email": "Qualified scientist email",
        }
        help_texts = {
            "adult_sponsor_name": "Usually a teacher or parent who oversees your project.",
        }
        widgets = {"summary": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, fair, **kwargs):
        super().__init__(*args, **kwargs)
        self.fair = fair
        self.fields["category"].queryset = fair.categories.all()
        self.fields["category"].required = True
        self.fields["category"].empty_label = "Choose a category"
        self.fields["adult_sponsor_name"].required = True
        self.fields["adult_sponsor_email"].required = True
        if self.instance.pk and self.instance.school_id:
            self.fields["school_name"].initial = self.instance.school.name
            self.fields["school_city"].initial = self.instance.school.city

    def save(self, commit=True):
        project = super().save(commit=False)
        name = self.cleaned_data["school_name"].strip()
        city = self.cleaned_data.get("school_city", "").strip()
        school = School.objects.filter(name__iexact=name, city__iexact=city).first()
        if school is None:
            school = School.objects.create(name=name, city=city)
        project.school = school
        if commit:
            project.save()
        return project


class BaseStudentFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        names = set()
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            key = (
                form.cleaned_data["first_name"].strip().lower(),
                form.cleaned_data["last_name"].strip().lower(),
            )
            if key in names:
                raise forms.ValidationError("Each team member should be listed once.")
            names.add(key)


def student_formset(fair, *, extra: int):
    return inlineformset_factory(
        Project,
        Student,
        formset=BaseStudentFormSet,
        fields=["first_name", "last_name", "grade", "email"],
        extra=extra,
        min_num=1,
        validate_min=True,
        max_num=fair.max_team_size,
        validate_max=True,
        can_delete=True,
        widgets={"grade": forms.NumberInput(attrs={"min": 1, "max": 12})},
    )


class SafetyAnswersForm(forms.Form):
    """One yes/no question per entry in the season's rules file."""

    def __init__(self, *args, ruleset, **kwargs):
        initial = kwargs.pop("answers", None) or {}
        super().__init__(*args, **kwargs)
        self.ruleset = ruleset
        for question in ruleset.questions:
            value = initial.get(question.key)
            self.fields[question.key] = forms.ChoiceField(
                label=question.prompt,
                help_text=question.help,
                choices=YES_NO,
                widget=forms.RadioSelect,
                required=question.show_if is None,
                initial=None if value is None else ("yes" if value else "no"),
            )

    def clean(self):
        cleaned = super().clean()
        answers = {key: cleaned.get(key) == "yes" for key in self.ruleset.question_keys}
        for question in self.ruleset.questions:
            if (
                question.show_if is not None
                and question.is_visible(self.ruleset.clean_answers(answers))
                and not cleaned.get(question.key)
            ):
                self.add_error(question.key, "Please answer this question.")
        return cleaned

    def answers(self) -> dict[str, bool]:
        raw = {key: self.cleaned_data.get(key) == "yes" for key in self.ruleset.question_keys}
        return self.ruleset.clean_answers(raw)


def answers_from_data(ruleset, data) -> dict[str, bool]:
    """Best-effort answers from a partially filled form, for the live preview."""
    raw = {key: data.get(key) == "yes" for key in ruleset.question_keys}
    return ruleset.clean_answers(raw)
