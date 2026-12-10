# Contributing to Judgeroom

Thank you for helping science fairs run more smoothly. Fair directors, safety
reviewers, judges, teachers and developers are all welcome here.

## Ways to help

- **Report a bug** or rough edge with the bug report template. Please never include
  students' personal information.
- **Update the forms rules** when a new season's official rules are published. See
  [docs/rules-data.md](docs/rules-data.md); no Python knowledge is needed.
- **Improve the code or docs** with a pull request.

## Development setup

```bash
python -m venv .venv && source .venv/bin/activate
```

```bash
pip install -e ".[dev]"
```

```bash
export DJANGO_DEBUG=1 && python manage.py migrate && python manage.py seed_demo
```

```bash
python manage.py runserver
```

The demo accounts are listed in the [README](README.md#try-the-demo-with-docker).

## Before you open a pull request

```bash
ruff check . && ruff format --check .
```

```bash
pytest
```

```bash
python manage.py check_rules && python manage.py makemigrations --check --dry-run
```

CI runs the same checks on Python 3.12 and 3.13 against PostgreSQL. To test against
PostgreSQL locally, set `DATABASE_URL=postgres://user:pass@localhost:5432/judgeroom`.

## Conventions

- Server-rendered Django templates with htmx for live updates; no front-end build step.
  Keep pages usable without JavaScript where practical.
- Business logic lives in plain modules (`services.py`, `scoring.py`, `normalization.py`,
  `assignment.py`) so it is easy to test; views stay thin.
- Every behavior change comes with a test.
- Write interface text for volunteers and students: short, plain and specific.
- Treat participant data as sensitive. Most participants are minors.
- Add an entry under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).

## Releasing (maintainers)

1. Move the `[Unreleased]` entries in `CHANGELOG.md` under a new version heading.
2. Bump `__version__` in `judgeroom/__init__.py` following [SemVer](https://semver.org).
3. Merge to `main`, then tag and push:

   ```bash
   git tag -a v1.1.0 -m "Judgeroom 1.1.0" && git push origin v1.1.0
   ```

Or open **Actions → Release → Run workflow** on `main` and enter the tag; the workflow
creates it. Either way it tests, builds and publishes the wheel, source archive and
Docker image, and creates the GitHub release with the CI build number.

## License

By contributing you agree that your contributions are licensed under the
[GNU AGPL v3.0 or later](LICENSE).
