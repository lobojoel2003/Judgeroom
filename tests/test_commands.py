import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from judgeroom.awards.handoff import build_handoff
from judgeroom.fairs.models import Fair
from judgeroom.judging.models import Score
from judgeroom.projects.models import Project


def test_check_rules(capsys):
    call_command("check_rules")
    assert "2026-27.yaml" in capsys.readouterr().out


def test_check_rules_fails_on_bad_file(settings, tmp_path):
    (tmp_path / "2030-31.yaml").write_text("schema_version: 1\nseason: '2030-31'\n")
    settings.JUDGEROOM_RULES_DIR = tmp_path
    with pytest.raises(CommandError):
        call_command("check_rules")


@pytest.mark.django_db
def test_seed_demo_and_import(tmp_path):
    call_command("seed_demo")
    fair = Fair.objects.get(slug="riverside-2027")
    assert fair.projects.count() == 31
    assert fair.projects.filter(status=Project.Status.APPROVED).count() == 24
    assert Score.objects.filter(project__fair=fair).count() > 40
    assert fair.awards.filter(place="best").count() == 1
    call_command("seed_demo")  # second run is a no-op
    assert Fair.objects.count() == 1

    path = tmp_path / "handoff.json"
    path.write_text(json.dumps(build_handoff(fair)))
    target = Fair.objects.create(
        name="State",
        slug="state",
        season=fair.season,
        registration_deadline=fair.registration_deadline,
        paperwork_deadline=fair.paperwork_deadline,
        fair_date=fair.fair_date,
    )
    call_command("import_handoff", "state", str(path))
    assert target.projects.count() == fair.projects.filter(advances=True).count()
    with pytest.raises(CommandError):
        call_command("import_handoff", "missing", str(path))
