# Security policy

Judgeroom stores information about students, most of whom are minors. We take
reports seriously and appreciate responsible disclosure.

## Supported versions

| Version | Supported |
| --- | --- |
| 1.x (latest release) | Yes |
| Older | No |

## Reporting a vulnerability

Please **do not open a public issue**. Report it privately through
[GitHub's private vulnerability reporting](https://github.com/lobojoel2003/Judgeroom/security/advisories/new)
with steps to reproduce, the affected version (shown in the page footer) and the impact.
We aim to acknowledge reports within a few days and to release a fix as soon as possible.

## Running Judgeroom safely

- Set a long random `DJANGO_SECRET_KEY` and serve the site only over HTTPS
  (`DJANGO_SECURE_SSL_REDIRECT=1`, `DJANGO_SECURE_HSTS_SECONDS`).
- Keep the media volume (uploaded forms) and database backups private and encrypted.
- Send judge sign-in links only to the judge; revoke them from the judge's page if one leaks.
- Delete a past season's uploaded forms once your fair's retention period ends.
