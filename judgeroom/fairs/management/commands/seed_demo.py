"""Create a realistic demo fair to explore Judgeroom (and to take screenshots).

    python manage.py seed_demo            # create it if missing
    python manage.py seed_demo --reset    # delete and recreate

Every demo account uses the password printed at the end.
"""

from __future__ import annotations

import datetime as dt
import random

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from judgeroom.awards.results import add_special, suggest_awards
from judgeroom.fairs.models import Fair, School, StaffRole
from judgeroom.fairs.setup import load_defaults
from judgeroom.judging.assignment import auto_assign
from judgeroom.judging.models import Judge, Rubric
from judgeroom.judging.scoring import save_score
from judgeroom.projects.models import Project, Student
from judgeroom.rules.engine import available_seasons
from judgeroom.safety.models import RequiredForm, ReviewEvent
from judgeroom.safety.services import sync_required_forms

SLUG = "riverside-2027"
PASSWORD = "judgeroom-demo"

SCHOOLS = [
    ("Lincoln High School", "Riverside"),
    ("Jefferson Middle School", "Riverside"),
    ("Westview Academy", "Fairmont"),
    ("Oak Ridge High School", "Oak Ridge"),
    ("Harbor STEM Magnet", "Bayport"),
    ("St. Mary's School", "Riverside"),
]

# (category, title, students [(first, last, grade)], school index, answers, status)
PROJECTS = [
    (
        "BCHM",
        "Turmeric as a natural pH indicator for classroom titrations",
        [("Maya", "Okafor", 10)],
        0,
        {"hazardous": True},
        "approved",
    ),
    (
        "MCRO",
        "Which kitchen sponges harbor the most bacteria after a week?",
        [("Ethan", "Park", 9), ("Lila", "Park", 9)],
        3,
        {"microorganisms": True},
        "approved",
    ),
    (
        "BEHA",
        "Does background music change how fast students solve puzzles?",
        [("Sofia", "Martinez", 11)],
        2,
        {"humans": True},
        "approved",
    ),
    (
        "PLNT",
        "Mycorrhizal fungi and drought tolerance in tomato seedlings",
        [("Noah", "Williams", 12)],
        0,
        {"microorganisms": True},
        "approved",
    ),
    (
        "ROBO",
        "A low-cost robotic arm that sorts recyclables by color",
        [("Aiden", "Chen", 11), ("Priya", "Shah", 11)],
        4,
        {},
        "approved",
    ),
    (
        "EAEV",
        "Microplastics in three Riverside creeks before and after storms",
        [("Grace", "Thompson", 10)],
        5,
        {},
        "approved",
    ),
    (
        "ANIM",
        "Do zebrafish prefer patterned or plain tank backgrounds?",
        [("Lucas", "Nguyen", 12)],
        3,
        {"vertebrates": True},
        "approved",
    ),
    (
        "PHYS",
        "Measuring the speed of sound with two smartphones",
        [("Hannah", "Kim", 9)],
        1,
        {},
        "approved",
    ),
    (
        "CHEM",
        "Biodegradable plastic from potato starch and vinegar",
        [("Omar", "Haddad", 10)],
        2,
        {"hazardous": True},
        "approved",
    ),
    (
        "SOFT",
        "A browser extension that flags misleading charts",
        [("Isabella", "Rossi", 12)],
        0,
        {"humans": True},
        "approved",
    ),
    (
        "ENEV",
        "Sand and charcoal filters for removing dye from water",
        [("James", "Wilson", 8)],
        1,
        {},
        "approved",
    ),
    (
        "BMED",
        "Grip strength and screen time in middle schoolers",
        [("Ava", "Johnson", 8), ("Zoe", "Lee", 8)],
        1,
        {"humans": True},
        "approved",
    ),
    (
        "CELL",
        "Antibacterial effect of honey types on E. coli K-12",
        [("Daniel", "Garcia", 12)],
        4,
        {"microorganisms": True, "institution": True},
        "approved",
    ),
    (
        "MATH",
        "Counting lattice paths that avoid a growing obstacle",
        [("Chloe", "Anderson", 11)],
        2,
        {},
        "approved",
    ),
    (
        "EGSD",
        "Passive cooling with 3D-printed window louvers",
        [("Mateo", "Lopez", 10)],
        3,
        {},
        "approved",
    ),
    (
        "EBED",
        "A wearable that warns hikers of heat stress",
        [("Emma", "Brown", 11)],
        0,
        {"humans": True},
        "approved",
    ),
    (
        "PHYS",
        "How magnet temperature affects eddy-current braking",
        [("Ryan", "Patel", 10)],
        4,
        {},
        "approved",
    ),
    (
        "BCHM",
        "Vitamin C loss in orange juice after opening",
        [("Mia", "Davis", 9)],
        5,
        {},
        "approved",
    ),
    (
        "PLNT",
        "Can coffee grounds replace fertilizer for radishes?",
        [("Leo", "Martin", 7)],
        1,
        {},
        "approved",
    ),
    (
        "BEHA",
        "Do color-coded notes improve vocabulary recall?",
        [("Amara", "Diallo", 9)],
        3,
        {"humans": True},
        "approved",
    ),
    (
        "PLNT",
        "Do LED light colors change basil growth rate?",
        [("Olivia", "Chen", 8)],
        2,
        {},
        "approved",
    ),
    (
        "PLNT",
        "Allelopathy: can black walnut leaves stop seed germination?",
        [("Ethan", "Brooks", 11)],
        5,
        {},
        "approved",
    ),
    (
        "PHYS",
        "Building a cloud chamber to see cosmic rays",
        [("Arjun", "Mehta", 12)],
        1,
        {},
        "approved",
    ),
    (
        "BEHA",
        "Does a growth-mindset message change quiz persistence?",
        [("Layla", "Hassan", 10)],
        4,
        {"humans": True},
        "approved",
    ),
    (
        "MCRO",
        "Fermenting kombucha: tracking pH and yeast activity",
        [("Ben", "Carter", 11)],
        5,
        {"microorganisms": True},
        "submitted",
    ),
    (
        "ANIM",
        "Backyard bird feeder preferences across seed types",
        [("Ella", "Robinson", 7)],
        1,
        {"vertebrates": True},
        "submitted",
    ),
    (
        "CELL",
        "CRISPR knockout of pigment genes in yeast",
        [("Julian", "Wright", 12)],
        4,
        {"dna": True, "microorganisms": True, "institution": True},
        "submitted",
    ),
    (
        "BMED",
        "Effect of caffeine on reaction time in teens",
        [("Nora", "Hughes", 11)],
        0,
        {"humans": True, "humans_risk": True},
        "changes",
    ),
    (
        "CHEM",
        "Rocket fuel efficiency of sugar-based propellants",
        [("Kai", "Morgan", 10)],
        2,
        {"hazardous": True, "hazardous_regulated": True},
        "changes",
    ),
    (
        "ROBO",
        "Self-balancing robot with a reinforcement-learning controller",
        [("Sam", "Rivera", 12)],
        3,
        {},
        "draft",
    ),
    ("EAEV", "Soil lead levels near old playgrounds", [("Ivy", "Bennett", 9)], 5, {}, "draft"),
]

# (first, last, organization, school index or None, categories, bias)
JUDGES = [
    ("Ana", "Ruiz", "Riverside University, Chemistry", None, ["CHEM", "BCHM", "MATS"], -9),
    ("David", "Okafor", "City Water Authority", None, ["EAEV", "ENEV", "PLNT"], 3),
    ("Helen", "Brooks", "Retired biology teacher", 0, ["MCRO", "CELL", "PLNT", "ANIM"], 8),
    ("Marcus", "Lee", "Brightline Robotics", None, ["ROBO", "EBED", "SOFT", "ETSD"], -4),
    ("Priya", "Raman", "Riverside General Hospital", None, ["BMED", "BEHA", "TMED", "CELL"], 1),
    ("Tom", "Fischer", "Fischer Engineering", 3, ["PHYS", "EGSD", "ETSD", "ROBO"], 11),
    ("Grace", "Wu", "Riverside University, Mathematics", None, ["MATH", "SOFT", "PHYS"], -12),
    ("Samuel", "Osei", "State Dept. of Natural Resources", None, ["ANIM", "EAEV", "PLNT"], 2),
    ("Laura", "Kim", "Harbor Biotech", None, ["CELL", "MCRO", "BCHM", "BMED"], -2),
    ("Jorge", "Medina", "Retired physics professor", None, [], 5),
    ("Rachel", "Stein", "Software engineer", None, ["SOFT", "MATH", "EBED", "BEHA"], 0),
    ("Kevin", "Walsh", "Westview Academy parent", 2, [], -6),
]

MINIMAL_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)


class Command(BaseCommand):
    help = "Create the Riverside demo fair with students, forms, judges, scores and awards."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo fair first.")
        parser.add_argument("--seed", type=int, default=2027)

    def handle(self, *args, reset=False, seed=2027, **options):
        if Fair.objects.filter(slug=SLUG).exists():
            if not reset:
                self.stdout.write("The demo fair already exists. Use --reset to rebuild it.")
                return
            fair = Fair.objects.get(slug=SLUG)
            Project.objects.filter(fair=fair).delete()
            fair.delete()
        with transaction.atomic():
            self._build(random.Random(seed))
        self.stdout.write(self.style.SUCCESS("Demo fair ready: /f/riverside-2027/"))
        self.stdout.write(
            f"Sign in with any of these (password: {PASSWORD}):\n"
            "  admin@example.org     site administrator\n"
            "  director@example.org  fair director\n"
            "  src@example.org       safety reviewer\n"
            "  judge@example.org     judge (Jorge Medina)\n"
            "  student@example.org   student (draft project)"
        )

    def _user(self, email, first, last, *, superuser=False):
        User = get_user_model()
        user = User.objects.filter(email=email).first()
        if user is None:
            if superuser:
                user = User.objects.create_superuser(email, PASSWORD)
            else:
                user = User.objects.create_user(email, PASSWORD)
        user.first_name, user.last_name = first, last
        user.set_password(PASSWORD)
        user.save()
        return user

    def _build(self, rng: random.Random) -> None:
        today = timezone.localdate()
        season = "2026-27" if "2026-27" in available_seasons() else available_seasons()[0]
        fair = Fair.objects.create(
            name="Riverside Regional Science & Engineering Fair",
            slug=SLUG,
            level=Fair.Level.REGIONAL,
            season=season,
            tagline="Thirty schools, one gym, and a lot of very good questions.",
            location="Riverside Community College Gym",
            contact_email="fair@example.org",
            registration_deadline=today + dt.timedelta(days=4),
            paperwork_deadline=today + dt.timedelta(days=7),
            fair_date=today + dt.timedelta(days=12),
            next_fair_name="State Science & Engineering Fair",
            judges_per_project=3,
            max_projects_per_judge=8,
            advance_per_category=1,
            judging_open=True,
        )
        load_defaults(fair)
        admin = self._user("admin@example.org", "Site", "Admin", superuser=True)
        director = self._user("director@example.org", "Dana", "Whitfield")
        reviewer = self._user("src@example.org", "Robert", "Alvarez")
        StaffRole.objects.create(fair=fair, user=director, role=StaffRole.Role.DIRECTOR)
        StaffRole.objects.create(fair=fair, user=reviewer, role=StaffRole.Role.REVIEWER)
        StaffRole.objects.get_or_create(fair=fair, user=admin, role=StaffRole.Role.DIRECTOR)

        schools = [School.objects.get_or_create(name=n, city=c)[0] for n, c in SCHOOLS]
        categories = {c.code: c for c in fair.categories.all()}

        projects: list[Project] = []
        quality: dict[int, float] = {}
        now = timezone.now()
        for index, (cat, title, team, school_ix, answers, status) in enumerate(PROJECTS):
            lead_first, lead_last, _grade = team[0]
            email = (
                "student@example.org"
                if status == "draft"
                and not any(p.owner.email == "student@example.org" for p in projects)
                else f"{lead_first}.{lead_last}.{index}@students.example.org".lower()
            )
            owner = self._user(email, lead_first, lead_last)
            project = Project.objects.create(
                fair=fair,
                owner=owner,
                title=title,
                summary="",
                category=categories[cat],
                school=schools[school_ix],
                adult_sponsor_name=["Ms. Alvarez", "Mr. Grant", "Dr. Iyer", "Mrs. Cole"][index % 4],
                adult_sponsor_email=f"sponsor{index % 4}@schools.example.org",
                qualified_scientist_name="Dr. Laura Kim" if answers.get("dna") else "",
                qualified_scientist_email="laura.kim@harborbio.example.org"
                if answers.get("dna")
                else "",
                answers=dict.fromkeys(answers, True),
                answered_at=None if status == "draft" else now,
            )
            for order, (first, last, grade) in enumerate(team):
                Student.objects.create(
                    project=project,
                    first_name=first,
                    last_name=last,
                    grade=grade,
                    email=owner.email if order == 0 else "",
                    order=order,
                )
            forms = sync_required_forms(project)
            submitted_at = now - dt.timedelta(days=rng.randint(8, 30), hours=rng.randint(0, 20))
            if status != "draft":
                project.submitted_at = submitted_at
                ReviewEvent.objects.create(
                    project=project, actor=owner, kind=ReviewEvent.Kind.SUBMITTED
                )
            for n, form in enumerate(forms):
                upload = status == "approved" or (status in ("submitted", "changes") and n % 4 != 3)
                if status == "draft" and n < 2:
                    upload = True
                if not upload:
                    continue
                form.file.save(f"form-{form.code}.pdf", ContentFile(MINIMAL_PDF), save=False)
                form.original_filename = f"Form {form.code} signed.pdf"
                form.uploaded_at = submitted_at + dt.timedelta(hours=n)
                form.status = RequiredForm.Status.SUBMITTED
                if status == "approved" or (status == "changes" and n % 3 == 0):
                    form.status = RequiredForm.Status.APPROVED
                    form.reviewed_by = reviewer
                    form.reviewed_at = submitted_at + dt.timedelta(days=2)
                if status == "changes" and form.prior_approval and form.status != "approved":
                    form.status = RequiredForm.Status.RETURNED
                    form.reviewed_by = reviewer
                    form.reviewed_at = submitted_at + dt.timedelta(days=2)
                    form.reviewer_note = (
                        "The qualified scientist's signature and date are missing on page 2."
                    )
                form.save()
            if status == "approved":
                project.status = Project.Status.APPROVED
                project.cleared_at = submitted_at + dt.timedelta(days=3)
                ReviewEvent.objects.create(
                    project=project, actor=reviewer, kind=ReviewEvent.Kind.CLEARED
                )
            elif status == "submitted":
                project.status = Project.Status.SUBMITTED
            elif status == "changes":
                project.status = Project.Status.CHANGES
                ReviewEvent.objects.create(
                    project=project,
                    actor=reviewer,
                    kind=ReviewEvent.Kind.CHANGES,
                    message="Please have your qualified scientist sign Form 2 and re-upload it. "
                    "Your risk assessment also needs the supervising adult's details.",
                )
            project.save()
            projects.append(project)
            quality[project.pk] = rng.uniform(58, 94)

        # Withdrawn example.
        withdrawn = projects[-1]
        withdrawn.status = Project.Status.WITHDRAWN
        withdrawn.save(update_fields=["status"])

        judges = []
        for first, last, org, school_ix, cats, bias in JUDGES:
            email = (
                "judge@example.org"
                if (first, last) == ("Jorge", "Medina")
                else f"{first}.{last}@judges.example.org".lower()
            )
            user = self._user(email, first, last)
            judge = Judge.objects.create(
                fair=fair,
                user=user,
                organization=org,
                school=schools[school_ix] if school_ix is not None else None,
            )
            judge.categories.set([categories[c] for c in cats if c in categories])
            judge.bias = bias
            judges.append(judge)
        # A declared conflict: Laura Kim mentors the CRISPR project.
        crispr = next(p for p in projects if p.title.startswith("CRISPR"))
        next(j for j in judges if j.user.last_name == "Kim").declared_conflicts.add(crispr)

        auto_assign(fair, seed=7)
        bias = {j.pk: j.bias for j in judges}
        rubric = Rubric.objects.get(fair=fair, is_default=True)
        criteria = list(rubric.criteria.all())
        assignments = [
            a
            for p in projects
            if p.status == Project.Status.APPROVED
            for a in p.assignments.select_related("judge__user", "judge__school")
        ]
        rng.shuffle(assignments)
        # Leave a few boards unscored, including some of the demo judge's.
        demo_judge_left = 3
        to_score = []
        for a in assignments:
            if a.judge.user.email == "judge@example.org" and demo_judge_left:
                demo_judge_left -= 1
                continue
            to_score.append(a)
        for a in to_score[: int(len(to_score) * 0.95)]:
            target = quality[a.project_id] + bias[a.judge_id] + rng.gauss(0, 3.5)
            points = {}
            for c in criteria:
                frac = max(0.0, min(1.0, (target + rng.gauss(0, 6)) / 100))
                points[c.pk] = round(frac * c.max_points)
            comment = rng.choice(
                [
                    "Clear question and careful controls. Next time, repeat each trial more.",
                    "Great poster! Your interview showed real ownership of the work.",
                    "Strong data analysis. Consider error bars on your main graph.",
                    "Creative approach. Explain why you chose your sample size.",
                    "",
                ]
            )
            save_score(a.judge, a.project, points, comment, client_saved_at=timezone.now())

        suggest_awards(fair)
        top = [p for p in projects if p.title.startswith("Microplastics")]
        if top:
            add_special(top[0], "Riverside Water Stewardship Award")
        sponge = [p for p in projects if p.title.startswith("Which kitchen")]
        if sponge:
            add_special(sponge[0], "Young Microbiologist Award")
