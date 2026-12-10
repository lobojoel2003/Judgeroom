<p align="center">
  <img src="docs/images/logo.svg" width="84" alt="Judgeroom logo">
</p>

<h1 align="center">Judgeroom</h1>

<p align="center">
  <strong>Science fair registration, safety review and judging, in one place.</strong><br>
  Free and open source for school, regional and state fairs.
</p>

<p align="center">
  <a href="https://github.com/lobojoel2003/Judgeroom/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/lobojoel2003/Judgeroom/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/lobojoel2003/Judgeroom/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/lobojoel2003/Judgeroom?sort=semver&color=0e7c66"></a>
  <a href="LICENSE"><img alt="License: AGPL-3.0-or-later" src="https://img.shields.io/badge/license-AGPL--3.0--or--later-0e7c66"></a>
  <img alt="Python 3.12 | 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab">
  <img alt="Django 6.1" src="https://img.shields.io/badge/django-6.1-0c4b33">
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#deploying">Deploying</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#versioning-builds-and-releases">Releases</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

<p align="center">
  <img src="docs/images/registration.png" alt="A student answers plain yes/no questions about their project while a panel lists the exact approval forms and due dates they need" width="900">
</p>

## Why Judgeroom?

School, regional and state science fairs register projects, check them against safety rules, assign judges by category while avoiding conflicts, score with rubrics, and send winners to the next fair. Volunteer fair directors usually run all of this on forms, spreadsheets and email.

Fairs in Society for Science's [affiliated fair network](https://societyforscience.org/isef/affiliated-fair-network/) (nearly 400 fairs across the US and more than 70 other countries) must also confirm, before the fair, that projects involving people, vertebrate animals or hazardous agents carry the right approval forms. That is easy to miss until judging day.

The existing options don't fit a volunteer-run fair well. [STEM Wizard](https://stemwizard.com/pricing) sells yearly plans with quote-only pricing. ProjectBoard's [showcase builder](https://projectboard.world/explore/showcase-builder/) is free up to 30 participants, then $500 to $5,000 per showcase, and focuses on online showcases. The one open-source system, [Science Fair In A Box](https://sourceforge.net/projects/sfiab/), was last updated in May 2015. Fairs keep rebuilding single-fair judging tools ([1](https://github.com/OpenSourcerer/judgement-day), [2](https://github.com/sanchezl391/Science-Fair-Judging-System), [3](https://github.com/25benjaminli/science_fair_judging)).

Judgeroom covers the whole season, from registration to the hand-off file for the next fair, and anyone can run it.

## Features

### Students get exactly the forms they need

Students answer plain questions: *Does your project involve people? Animals? Bacteria?* As they answer, a panel lists the exact approval forms, who signs each one, why it's needed and its due date. Forms that must be approved **before experimentation starts** are highlighted, so nobody finds out on fair day. Students upload signed forms (PDF or a phone photo) and follow their project from draft to cleared.

The question-to-form logic lives in a [yearly rules file](judgeroom/rules/data/2026-27.yaml) that the community can maintain. See [docs/rules-data.md](docs/rules-data.md).

### The safety committee works from one queue

<p align="center">
  <img src="docs/images/safety-queue.png" alt="Safety review queue listing projects with risk areas, form status badges and review buttons" width="900">
</p>

Every project's risk areas (human participants, vertebrate animals, biological agents, hazardous materials) and form status fit on one screen. The queue sorts by what is waiting for a reviewer and by the earliest deadline, and can be filtered by risk area. Reviewers approve or return each form with a note, request changes, and clear the project, which moves them straight to the next one. Every action is kept in an audit trail.

<p align="center">
  <img src="docs/images/safety-review.png" alt="Reviewing one project: each form with its upload, approve and return buttons, plus the student's answers" width="900">
</p>

### Judges scan a QR code and score on their phone

<p align="center">
  <img src="docs/images/judging-phones.png" alt="Three phone screens: scoring with sliders and one-tap values, an offline banner with a score saved on the phone, and a blocked conflict of interest" width="900">
</p>

- **Scan to score.** Each board gets a printable label with a QR code. Judges sign in with a personal link (no password to remember) and scan; the scoring screen opens with large sliders, +/− buttons and one-tap values for each rubric criterion.
- **Works when gym Wi-Fi drops.** A service worker keeps each judge's assigned boards available offline. Scores are saved on the phone first and sync automatically when the connection returns, and retries never create duplicates.
- **Conflicts are blocked automatically.** A judge can't score a project from their own school, a project they declared a conflict with, or one where they are the adult sponsor or qualified scientist. A shared last name with a student is flagged as a warning.

<p align="center">
  <img src="docs/images/board-labels.png" alt="Printable board labels with large board codes, project titles and QR codes" width="720">
</p>

### Directors see the whole fair at a glance

<p align="center">
  <img src="docs/images/dashboard.png" alt="Director dashboard with projects, safety clearance, judge coverage, scores and a warning listing projects that aren't cleared yet" width="900">
</p>

- A dashboard that warns early: *"6 projects aren't cleared and the fair is in 12 days"*, with the missing forms for each.
- Judges added one at a time or from a CSV, each emailed a sign-in link.
- **Automatic judge assignment** by category: every cleared project gets the configured number of judges, the least-loaded specialist first, per-judge limits respected and conflicts avoided.
- **Normalized results.** Scores are rescaled per judge so harsh and lenient judges even out, with a calibration chart showing how each judge scores compared with the fair average.

<p align="center">
  <img src="docs/images/results.png" alt="Results page with rankings per category, raw and normalized scores, place selectors and judge calibration" width="900">
</p>

- **Awards in a few clicks.** "Suggest awards" fills empty places from the normalized ranking without overriding your choices. The awards slides present themselves (first place is revealed last) or export to PDF.
- **Hand-off to the next fair.** One JSON or CSV file with students, sponsors, safety answers, approved forms, awards and scores. Another Judgeroom fair imports it directly.
- CSV exports for projects, safety forms, judges, assignments, scores and results.

<p align="center">
  <img src="docs/images/awards-slide.jpg" alt="Awards ceremony slide for Behavioral and Social Sciences showing third, second and first place" width="900">
</p>

## Quick start

### Try the demo with Docker

```bash
JUDGEROOM_SEED_DEMO=1 docker compose up --build
```

Open <http://localhost:8000/f/riverside-2027/>. The demo fair has 30 projects, 12 judges, scores and awards. Every demo account uses the password `judgeroom-demo`:

| Email | Role |
| --- | --- |
| `director@example.org` | Fair director |
| `src@example.org` | Safety reviewer |
| `judge@example.org` | Judge (try it on a phone-sized window) |
| `student@example.org` | Student with a draft project |
| `admin@example.org` | Site administrator (can create fairs) |

### Run it locally for development

Requires Python 3.12 or newer. SQLite is used unless `DATABASE_URL` is set.

```bash
python -m venv .venv && source .venv/bin/activate
```

```bash
pip install -e ".[dev]"
```

```bash
export DJANGO_DEBUG=1
```

```bash
python manage.py migrate && python manage.py seed_demo
```

```bash
python manage.py runserver
```

Run the checks the CI runs:

```bash
ruff check . && ruff format --check . && pytest
```

## Deploying

Judgeroom ships as a Docker image built by CI: `ghcr.io/lobojoel2003/judgeroom`, tagged by version (`1.0.0`, `1.0`, `latest`) and `edge` for the main branch. The container runs migrations on start, serves static files itself (WhiteNoise) and runs as a non-root user. Uploaded forms live in the `/data/media` volume; back it up together with the database.

The included [`docker-compose.yml`](docker-compose.yml) runs Judgeroom with PostgreSQL 16 on one server. Put it behind a TLS-terminating proxy (Caddy, nginx, a load balancer), then create the first administrator and a fair:

```bash
docker compose exec web python manage.py createsuperuser
```

Sign in, choose **Create a fair**, and invite your team from the fair's **Team** page.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | **Required in production.** A long random string. |
| `DJANGO_ALLOWED_HOSTS` | Your domain, for example `fair.example.org`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://fair.example.org` |
| `DATABASE_URL` | `postgres://user:pass@host:5432/judgeroom` (defaults to SQLite). |
| `JUDGEROOM_PUBLIC_URL` | Base URL used in emailed sign-in links. |
| `DJANGO_EMAIL_BACKEND`, `DJANGO_EMAIL_HOST`, `DJANGO_EMAIL_PORT`, `DJANGO_EMAIL_HOST_USER`, `DJANGO_EMAIL_HOST_PASSWORD`, `DJANGO_EMAIL_USE_TLS` | SMTP for invitations and password resets. |
| `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_HSTS_SECONDS` | HTTPS hardening. |
| `JUDGEROOM_TIME_ZONE` | Fair time zone (default `America/New_York`). |
| `JUDGEROOM_MAX_FORM_UPLOAD_MB`, `JUDGEROOM_INVITE_MAX_AGE_DAYS` | Upload size limit (10 MB) and sign-in link lifetime (30 days). |

See [`.env.example`](.env.example) for the full list. `GET /healthz` returns the status, database connectivity and the exact version and build.

## How it works

```mermaid
flowchart LR
  S[Student] -->|answers questions| R[Rules file<br/>2026-27.yaml]
  R -->|required forms + due dates| F[Form checklist]
  S -->|uploads signed forms| F
  F --> Q[Safety review queue]
  Q -->|cleared| A[Automatic judge assignment]
  A --> J[Judge phones<br/>QR + offline queue]
  J -->|scores| N[Per-judge normalization]
  N --> W[Awards, slides, CSV]
  W --> H[Hand-off file<br/>to the next fair]
```

### Forms rules data

Each season is one YAML file in [`judgeroom/rules/data/`](judgeroom/rules/data/). It lists the questions students answer, the risk flags shown to reviewers, and which forms each combination of answers requires:

```yaml
- code: "5A"
  title: "Vertebrate Animal Form (school, home or field)"
  when: { all: [vertebrates, { not: institution }] }
  reason: "Your project involves vertebrate animals outside a research institution."
  due: paperwork_deadline
  prior_approval: true
```

`python manage.py check_rules` validates every file, and CI runs it on every pull request. The rules file paraphrases the official international rules as a convenience. **Fair directors and safety committees must check it against the current official rules each season.** How to add a new season: [docs/rules-data.md](docs/rules-data.md).

### Score normalization

Every score becomes a percentage of its rubric maximum. For each judge we estimate their personal mean and spread, shrunk toward the fair-wide mean *M* and spread *S* with a prior weight of *k* = 2 scores, so a judge who scored one project is only lightly adjusted while a judge who scored ten is fully calibrated:

```
m_j = (n_j · mean_j + k · M) / (n_j + k)
s_j = √((n_j · var_j + k · S²) / (n_j + k))
normalized = M + (raw − m_j) / s_j · S
```

A project's score is the mean of its normalized scores, ranked within its category; ties are broken by raw mean, then by the number of judges. The math is in [`judgeroom/judging/normalization.py`](judgeroom/judging/normalization.py), pure Python with tests showing that equal projects judged by a harsh and a lenient panel end up level.

### Conflicts of interest

| Conflict | Effect |
| --- | --- |
| Judge's school (they work there or a child attends) is the project's school | Blocked |
| Judge declared a conflict with the project | Blocked |
| Judge is the project's adult sponsor or qualified scientist | Blocked |
| Judge is a student on the project | Blocked |
| Judge shares a last name with a student | Warning; never auto-assigned |

### Offline judging

Judges' pages register a service worker that caches their judging list and the scoring page of every assigned board. Scoring the board saves the score to a queue in `localStorage` with a random `client_id` and the time the judge pressed save. The queue is sent whenever the phone is online; the server treats a repeated `client_id` as a duplicate and ignores a copy older than the score it already has, so retries are always safe. Signing out clears the cached pages.

### Hand-off to the next fair

Mark projects as advancing on the results page, then download the hand-off JSON or CSV from **Exports**. The JSON format is documented in [docs/handoff-format.md](docs/handoff-format.md); a receiving Judgeroom fair imports it from **Exports → Import a hand-off file** or with `python manage.py import_handoff <fair-slug> handoff.json`. Imported students claim their accounts through "Forgot your password?".

### Project layout

```
judgeroom/
  accounts/   custom user model (email sign-in), sign-in links
  fairs/      fairs, categories, schools, roles, dashboard, management commands
  projects/   registration wizard, student project page
  safety/     required forms, uploads, review queue, audit trail
  judging/    judges, rubrics, assignment, conflicts, scoring, normalization, QR labels
  awards/     results, awards, slides, CSV exports, hand-off import/export
  rules/      forms rules engine and the yearly data files
  templates/  server-rendered pages (htmx for live updates)
  static/     one stylesheet, htmx, the offline scoring queue
tests/        pytest suite (rules, normalization, workflows, permissions, exports)
```

## Versioning, builds and releases

- **Versions** follow [Semantic Versioning](https://semver.org). The version lives in [`judgeroom/__init__.py`](judgeroom/__init__.py) and every change is recorded in [CHANGELOG.md](CHANGELOG.md).
- **Build numbers** come from the CI run number. CI stamps the build number, commit and date into each wheel and Docker image, and Judgeroom shows them in every page footer and at `/healthz` (for example `1.0.0+build.7.3f2c1ab`).
- **Releases** are cut by pushing a tag that matches the version (for example `v1.0.0`) or by running the Release workflow from the Actions tab with that tag. The workflow runs the full CI, builds the wheel and source archive, publishes the Docker image and creates a GitHub release with notes from the changelog and `SHA256SUMS`.

| Workflow | Runs on | What it does |
| --- | --- | --- |
| [`ci.yml`](.github/workflows/ci.yml) | Every push to `main` and pull request | Ruff lint and format; tests on Python 3.12 and 3.13 against PostgreSQL 16; rules validation; migration and `check --deploy` checks; Docker build with a container smoke test; publishes `edge` and `sha-…` images from `main`. |
| [`release.yml`](.github/workflows/release.yml) | Tags `v*.*.*`, or run manually with a tag | Runs CI, checks the tag matches the version, builds distributions with build metadata, pushes `X.Y.Z`, `X.Y` and `latest` images, creates the GitHub release. |
| [Dependabot](.github/dependabot.yml) | Weekly | Updates Python packages, GitHub Actions and the Docker base image. |

## Privacy and security

Most participants are minors, so Judgeroom collects only what a fair needs. Uploaded forms are never served from a public URL: only the student who uploaded them, the safety committee and fair directors can open them. Judges see project titles, categories and summaries, not paperwork. CSV exports neutralize spreadsheet formulas. Sign-in links expire and can be revoked per judge. Please report vulnerabilities privately; see [SECURITY.md](SECURITY.md).

## Contributing

Bug reports, rules updates for new seasons, translations and code are all welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Judgeroom is free software under the [GNU Affero General Public License v3.0 or later](LICENSE). If you run a modified version for others, you must share your changes with them.

Judgeroom is an independent project and is not affiliated with or endorsed by Society for Science.
