# Changelog

All notable changes to Judgeroom are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-10

The first public release: one place to run a science fair, from registration to the
hand-off file for the next fair.

### Students

- Registration wizard: project details, team of up to three students, school and adult sponsor.
- Plain yes/no safety questions with a live panel listing the exact approval forms,
  who signs each one, why it is needed and its due date. Forms that need approval before
  experimentation are highlighted.
- Project page with a form checklist, PDF and photo uploads, reviewer feedback, activity
  history and, once results are published, awards and judges' comments.

### Safety review

- One review queue filtered by status and risk area, sorted by waiting work and deadlines.
- Approve or return each form with a note, request changes, comment, and clear a project
  (then jump to the next one). Full audit trail.
- Uploaded forms are only visible to the student, reviewers and directors.

### Judging

- Judges sign in with expiring, revocable links; directors add judges one by one or from CSV.
- Automatic assignment by category with per-judge limits, specialist preference and
  round-robin coverage; manual assignment with conflict checks.
- Conflict detection: judge's school, declared conflicts, sponsor or qualified scientist,
  student on the project (blocked); shared last name (warning).
- Printable board labels with QR codes; scanning opens the phone scoring screen.
- Phone scoring with sliders, +/− buttons and one-tap values; works offline through a
  service worker and an idempotent sync queue.

### Results and awards

- Per-judge score normalization with shrinkage for judges with few scores, judge
  calibration chart and rankings per category.
- Award places, best in fair, special awards and advancement, with "Suggest awards".
- Awards ceremony slides (HTML presenter with reveal and PDF export) and a public winners page.
- CSV exports for projects, safety forms, judges, assignments, scores and results.
- Hand-off JSON and CSV for the next-level fair, with import at the receiving fair.

### Platform

- Django 6.1, PostgreSQL (SQLite for development), htmx, no front-end build step.
- Yearly, community-maintained forms rules files with a validator (`check_rules`);
  2026–27 season included.
- Director dashboard with clearance, coverage and scoring progress and an early warning
  for projects that are not cleared.
- Docker image with health check, non-root user and WhiteNoise static files;
  `docker-compose.yml` with PostgreSQL 16.
- Version and build metadata in every page footer and at `/healthz`.
- CI on Python 3.12 and 3.13 against PostgreSQL, Docker smoke test, tagged releases
  publishing wheels, source archives and GHCR images.

[Unreleased]: https://github.com/lobojoel2003/Judgeroom/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/lobojoel2003/Judgeroom/releases/tag/v1.0.0
