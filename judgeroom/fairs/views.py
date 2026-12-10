from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from judgeroom.accounts.tokens import login_url
from judgeroom.mail import notify
from judgeroom.safety.services import refresh_due_dates

from .access import DIRECTOR, JUDGE, STUDENT, fair_view, forget_roles
from .dashboard import dashboard_data
from .forms import CategoryFormSet, CreateFairForm, FairSettingsForm, StaffInviteForm
from .models import StaffRole
from .setup import load_defaults


@fair_view()
def fair_detail(request):
    fair = request.fair
    my_projects = []
    if STUDENT in request.roles:
        my_projects = list(fair.projects.filter(owner=request.user).select_related("category"))
    return render(
        request,
        "fairs/detail.html",
        {
            "fair": fair,
            "ruleset": fair.ruleset,
            "categories": fair.categories.all(),
            "my_projects": my_projects,
            "roles": request.roles,
            "JUDGE": JUDGE,
            "STUDENT": STUDENT,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def create_fair(request):
    if not request.user.is_superuser:
        raise PermissionDenied("Only site administrators can create fairs.")
    form = CreateFairForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            fair = form.save()
            StaffRole.objects.create(fair=fair, user=request.user, role=StaffRole.Role.DIRECTOR)
            if form.cleaned_data.get("load_defaults"):
                load_defaults(fair)
        messages.success(request, f"{fair.name} is ready. Invite your team next.")
        return redirect("fairs:dashboard", fair.slug)
    return render(request, "fairs/create.html", {"form": form})


@fair_view(DIRECTOR)
def dashboard(request):
    fair = request.fair
    return render(
        request,
        "fairs/dashboard.html",
        {"fair": fair, "d": dashboard_data(fair), "nav_active": "dashboard"},
    )


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def fair_settings(request):
    fair = request.fair
    old_deadlines = fair.deadlines
    form = FairSettingsForm(request.POST or None, instance=fair)
    if request.method == "POST" and form.is_valid():
        fair = form.save()
        if fair.deadlines != old_deadlines:
            updated = refresh_due_dates(fair)
            if updated:
                messages.info(request, f"Updated due dates on {updated} forms.")
        messages.success(request, "Settings saved.")
        return redirect("fairs:settings", fair.slug)
    return render(
        request, "fairs/settings.html", {"fair": fair, "form": form, "nav_active": "dashboard"}
    )


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def categories(request):
    fair = request.fair
    formset = CategoryFormSet(request.POST or None, queryset=fair.categories.all(), prefix="cat")
    if request.method == "POST" and formset.is_valid():
        codes = set()
        duplicate = False
        for f in formset.forms:
            if f.cleaned_data and not f.cleaned_data.get("DELETE"):
                code = f.cleaned_data["code"]
                duplicate = duplicate or code in codes
                codes.add(code)
        if duplicate:
            messages.error(request, "Each category needs its own code.")
        else:
            instances = formset.save(commit=False)
            for obj in formset.deleted_objects:
                obj.delete()
            for obj in instances:
                obj.fair = fair
                obj.save()
            messages.success(request, "Categories saved.")
            return redirect("fairs:categories", fair.slug)
    return render(
        request,
        "fairs/categories.html",
        {"fair": fair, "formset": formset, "nav_active": "dashboard"},
    )


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def team(request):
    fair = request.fair
    form = StaffInviteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        User = get_user_model()
        user = User.objects.get_or_invite(
            form.cleaned_data["email"],
            first_name=form.cleaned_data["first_name"],
            last_name=form.cleaned_data["last_name"],
        )
        role, created = StaffRole.objects.get_or_create(
            fair=fair, user=user, role=form.cleaned_data["role"]
        )
        forget_roles(user)
        if created:
            link = login_url(user, request) if not user.has_usable_password() else None
            _send_invite(request, fair, user, role, link)
            messages.success(request, f"Added {user} as {role.get_role_display().lower()}.")
        else:
            messages.info(request, f"{user} already has that role.")
        return redirect("fairs:team", fair.slug)
    staff = list(fair.staff.select_related("user"))
    for r in staff:
        r.link = None if r.user.has_usable_password() else login_url(r.user, request)
    return render(
        request,
        "fairs/team.html",
        {"fair": fair, "form": form, "staff": staff, "nav_active": "dashboard"},
    )


@fair_view(DIRECTOR)
@require_POST
def team_remove(request, role_id):
    fair = request.fair
    role = get_object_or_404(StaffRole, pk=role_id, fair=fair)
    if role.user == request.user and role.role == StaffRole.Role.DIRECTOR:
        messages.error(request, "You can't remove yourself as director.")
    else:
        role.delete()
        messages.success(request, f"Removed {role.user} ({role.get_role_display().lower()}).")
    return redirect("fairs:team", fair.slug)


def _send_invite(request, fair, user, role, link):
    what = "fair director" if role.role == DIRECTOR else "safety reviewer"
    lines = [
        f"Hello {user.display_name},",
        "",
        f"You've been added as a {what} for {fair.name} on Judgeroom.",
    ]
    if link:
        lines += ["", "Sign in with this link (no password needed):", link]
    lines += ["", "Thank you for volunteering!"]
    notify(f"You're on the {fair.name} team", "\n".join(lines), [user.email])
