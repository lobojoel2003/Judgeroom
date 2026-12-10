# Hand-off file format

When projects advance from one fair to the next, the sending fair downloads a
**hand-off file** (Director → Exports → Download JSON) and the receiving fair imports
it (Exports → Import a hand-off file, or `python manage.py import_handoff`). A CSV
version with the same information, one row per project, is available for fairs that
don't use Judgeroom.

## JSON, format version 1

```json
{
  "format": "judgeroom.handoff",
  "format_version": 1,
  "generated_at": "2027-03-06T17:42:10-05:00",
  "generator": "Judgeroom 1.0.0+build.12.3f2c1ab",
  "source_fair": {
    "name": "Riverside Regional Science & Engineering Fair",
    "slug": "riverside-2027",
    "level": "regional",
    "season": "2026-27",
    "location": "Riverside Community College Gym",
    "fair_date": "2027-03-06",
    "contact_email": "fair@example.org"
  },
  "destination_fair": "State Science & Engineering Fair",
  "projects": [
    {
      "source_code": "EAEV-006",
      "title": "Microplastics in three Riverside creeks before and after storms",
      "summary": "",
      "category": { "code": "EAEV", "name": "Earth & Environmental Sciences" },
      "school": { "name": "St. Mary's School", "city": "Riverside", "region": "" },
      "students": [
        { "first_name": "Grace", "last_name": "Thompson", "grade": 10, "email": "grace@example.org" }
      ],
      "contact_email": "grace@example.org",
      "adult_sponsor": { "name": "Mr. Grant", "email": "sponsor1@schools.example.org" },
      "qualified_scientist": { "name": "", "email": "" },
      "answers": { "humans": false, "vertebrates": false, "microorganisms": false },
      "flags": [],
      "awards": ["First place, Earth & Environmental Sciences", "Riverside Water Stewardship Award"],
      "rank_in_category": 1,
      "normalized_score": 88.41,
      "judge_count": 3,
      "safety": {
        "status": "approved",
        "cleared_at": "2027-02-18T10:03:44-05:00",
        "forms": [
          { "code": "1B", "title": "Approval Form", "status": "approved",
            "reviewed_by": "Robert Alvarez", "reviewed_at": "2027-02-17T09:12:00-05:00" }
        ]
      }
    }
  ]
}
```

## Field notes

- `answers` holds the safety-question answers keyed by the source season's question
  keys. The receiving fair re-evaluates them against its own season's rules file.
- `safety.forms` records what the sending fair's committee approved. Signed files are
  **not** included; the receiving fair's committee reviews paperwork again.
- `normalized_score` is a percentage (0–100) after per-judge normalization at the
  sending fair. It is informational; scores are not comparable across fairs.
- New fields may be added within format version 1. Importers must ignore fields they
  don't know. Removing or changing a field requires a new `format_version`.

## What import does

For every project in the file, the receiving fair:

1. Skips it if it was already imported (matched by source fair name and `source_code`).
2. Finds or creates an account for the first student (or `contact_email`) without a
   password. The student claims it with "Forgot your password?".
3. Creates the project with its students, school, sponsors and answers, maps the
   category by code (then by name), and builds the form checklist from the receiving
   fair's rules file.
4. Sends the project to the receiving fair's safety queue with a note of its awards
   and the forms approved at the sending fair.
