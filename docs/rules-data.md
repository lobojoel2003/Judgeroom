# Forms rules data

Judgeroom decides which approval forms a project needs from a **rules file**: one
YAML file per season in [`judgeroom/rules/data/`](../judgeroom/rules/data/). Each fair
picks its season in **Settings**. Nothing about the forms is hard-coded, so when the
official rules change, the community updates a data file, not the code.

> The bundled files paraphrase the International Rules & Guidelines that Society for
> Science publishes for affiliated fairs. They are a convenience, not the official
> rules. Fair directors and Scientific Review Committees must check them against the
> current official rules every season.

## File structure

```yaml
schema_version: 1          # bump only when the format itself changes
season: "2026-27"          # must match the file name
title: "Affiliated fair forms, 2026–27 season"
source_name: "International Rules & Guidelines (Society for Science)"
source_url: "https://…"    # shown to students next to their form list

questions:                 # asked in this order
  - key: humans
    prompt: "Does your project involve people?"
    help: "Surveys, interviews, taste tests…"
  - key: humans_risk
    show_if: humans        # a follow-up, only asked when the condition is true
    prompt: "Could taking part be more than everyday risk for anyone?"

flags:                     # risk areas shown in the safety review queue
  - key: phba
    label: "Biological agents"
    when: { any: [microorganisms, dna, tissues] }

forms:
  - code: "6A"
    title: "Potentially Hazardous Biological Agents Risk Assessment Form"
    when: { any: [microorganisms, dna, tissues] }
    reason: "Your project involves microorganisms, DNA work or tissues."
    signers: ["SRC or IBC", "Qualified scientist or designated supervisor"]
    due: paperwork_deadline   # registration_deadline | paperwork_deadline | fair_date
    timing: "SRC/IBC approval before experimentation begins"
    prior_approval: true      # highlighted as "Before you start"

default_categories:        # offered when a director creates a fair
  - { code: CHEM, name: "Chemistry" }

default_rubric:            # offered when a director creates a fair
  name: "Science & engineering projects"
  criteria:
    - { name: "Creativity", max_points: 20, description: "…" }
```

## Conditions

A `when:` or `show_if:` value is one of:

| Condition | True when |
| --- | --- |
| `always` | Always |
| `humans` | The student answered "yes" to the question with that key |
| `{ all: [a, b] }` | Every listed condition is true |
| `{ any: [a, b] }` | At least one listed condition is true |
| `{ not: a }` | The condition is false |

Conditions nest, for example `{ all: [vertebrates, { not: institution }] }`. Answers to
a follow-up question count as "no" whenever its `show_if` is false.

## Adding a new season

1. Copy the latest file, for example `2026-27.yaml` to `2027-28.yaml`, and set `season: "2027-28"`.
2. Update questions, flags and forms to match the new official rules. Keep question keys
   stable where the meaning hasn't changed, so imported projects keep their answers.
3. Run the validator. It reports every problem at once: unknown question keys,
   duplicate form codes, bad due dates and malformed conditions.

   ```bash
   python manage.py check_rules
   ```

4. Add or adjust a test in `tests/test_rules.py` for any changed rule.
5. Open a pull request that links to the official rule for each change.

Existing fairs keep using their season until a director changes it. Changing a fair's
season (or its dates) updates every project's checklist; forms that are no longer
needed but already have an upload are kept and marked "No longer needed".
