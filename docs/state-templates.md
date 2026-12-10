# State templates

A state template is a YAML file in `damready/plans/state_templates/`. It describes one jurisdiction's
Emergency Action Plan format. The plan PDF, the field card, the starter flowcharts and the upkeep schedule
are all driven by it, so adding or correcting a state needs no Python.

## Inheritance

`fema.yaml` is the complete base template, following FEMA P-64 (2013). A state file usually starts with
`extends: FEMA` and overrides only what differs. Dictionaries are merged key by key; lists (levels,
sections, conditions...) replace the parent's list entirely.

## Keys

| Key | Required | Meaning |
| --- | --- | --- |
| `code` | yes | Unique code, usually the two-letter state code (`WI`). |
| `name` | yes | Name shown in the template picker, e.g. `Wisconsin (DNR)`. |
| `state` | no | Two-letter state code; new dams in this state get this template. |
| `title` | yes | Document title on the cover. |
| `agency.name` / `agency.short` | yes | Reviewing agency, long and short form. `{agency}` in responsibility parties is replaced by `agency.name`. |
| `regulation` | no | The rule that requires the plan, printed on the cover. |
| `source.title` / `source.url` | no | The official template this file follows. |
| `review_status` | no | `guidance`, `verified` or `unverified`. Unverified templates show a notice in the app. |
| `review_note` | no | Shown with the notice and on the settings page. |
| `requirements.contact_verification_months` | no | How often contacts confirm (default 12). |
| `requirements.annual_review` | no | Whether an annual review row prints in the maintenance table. |
| `requirements.plan_update_years` | no | Full update interval. |
| `requirements.exercises` | no | List of `{kind, every_years, label}`. `kind` is one of `orientation`, `drill`, `tabletop`, `functional`, `full_scale`. Damready schedules each one. A completed exercise of a bigger kind satisfies a smaller one. |
| `levels` | yes | Ordered list of emergency levels: `code`, `name`, `short`, `color`, `summary`, `description`, `default_actions`. |
| `conditions` | yes | The detection table: `{event, situations: [{level, text}]}`. |
| `responsibilities` | no | `{party, category, duties}` per party. |
| `termination.default` | no | Default termination and follow-up text. |
| `call_trees` | no | Starter flowchart per level code, as nested `{category, children}` using the contact categories below. Missing roles are skipped and their children kept. `downstream` and `utility` add every matching contact. |
| `sections` | yes | Ordered list of plan sections: `{id, number, title, block, default}`. |

Contact categories: `owner`, `operator`, `engineer`, `emergency_911`, `local_ema`, `state_ema`,
`state_dam_safety`, `nws`, `law_enforcement`, `downstream`, `utility`, `contractor`, `other`.

### Section blocks

Each section is rendered by one block template in `damready/templates/documents/blocks/`:

| Block | Renders |
| --- | --- |
| `cover` | Cover page with the 911 banner, dam facts and level legend. |
| `signatures` | Approval and concurrence page, one row per responsible party. |
| `toc` | Contents with page numbers. |
| `flowcharts` | One landscape page per level with the call-down flowchart. |
| `text` | Free text; the `default` is editable per plan. `{dam}` is replaced by the dam name. |
| `dam_description` | Dam facts, directions and description. |
| `responsibilities` | Responsibilities by party. |
| `detection` | Level definitions and the detection table. |
| `notification` | Calling guidance and a call script per level. |
| `actions` | The owner's actions per level (editable per plan). |
| `termination` | Termination text and a follow-up report form. |
| `inundation` | Map, scenarios and the at-risk table. |
| `maintenance` | What is reviewed, confirmed and exercised, and how often. |
| `contacts` | Contact directory. |
| `plan_holders` | Distribution list. |
| `records` | Annual reviews, contact verification and exercise log. |
| `revisions` | Record of revisions. |

A section must have a known block, and every template needs a `flowcharts` section.

## Adding or verifying a state

1. Get the state's official EAP template or rule and note its section order and headings, the names and
   definitions of its emergency levels (some states use "Condition A/B/C"), required forms, and how often
   contacts must be verified and the plan exercised.
2. Copy `wi.yaml` to `xx.yaml`, set `code`, `name`, `state`, `agency`, `regulation` and `source`.
3. Override `levels`, `sections`, `conditions` or `requirements` where the state differs from FEMA.
4. Set `review_status: verified` only after comparing the generated PDF with the official template page by
   page (`python manage.py export_plan --demo --out /tmp/out` after switching the demo plan's template).
5. Run `pytest tests/test_state_templates.py`. Every file is validated: unknown blocks, duplicate ids,
   conditions pointing at missing levels and bad exercise kinds all fail the tests.
6. Open a pull request linking the official template.
