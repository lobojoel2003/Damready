# State templates

A state template is a YAML file in `damready/plans/state_templates/`. It describes one jurisdiction's
Emergency Action Plan format. The plan PDF, the field card, the starter flowcharts, the state numbers offered
on the Contacts page and the upkeep schedule are all driven by it, so adding or correcting a state needs no
Python.

| File | Follows | Status |
| --- | --- | --- |
| `fema.yaml` | FEMA P-64 (2013). The base every state file extends. | Guidance |
| `wi.yaml` | Wisconsin DNR EAP template, revised March 2026 | Verified 2026-12-12 |
| `ri.yaml` | RIEMA/RIDEM Dam EAP template, revised April 2025 | Verified 2026-12-12 |

## Emergency levels are severities, not numbers

States number their levels differently. In Wisconsin's template, Level 1 is *failure imminent or has
happened*; in Rhode Island's and in FEMA's guidance, Level 1 is the least severe. Every level therefore has a
**severity code**, and plans store that code, never the number:

| Code | Meaning |
| --- | --- |
| `nonfailure` | Unusual or non-failure event |
| `potential` | Potential failure, developing |
| `imminent` | Failure imminent, in progress or has happened (required in every template) |
| `high_flow` | Optional: high flow, no danger of failure |

Each template lists its levels in the order the state prints them, with the state's own `name` ("Level 1:
Failure imminent or has happened") and `short` label ("Level 1"). `guidance_label` overrides how the guidance
table names a level (Rhode Island's Appendix G says "Non-failure", "Potential failure", "Imminent failure").

## Inheritance

`fema.yaml` is complete. A state file usually starts with `extends: FEMA` and overrides what differs.
Dictionaries are merged key by key; lists (levels, sections, conditions...) replace the parent's list
entirely. The glossary, preventive actions and forms in `fema.yaml` are shared unless a state replaces them.

## Keys

| Key | Required | Meaning |
| --- | --- | --- |
| `code` | yes | Unique code, usually the two-letter state code (`WI`). |
| `name` | yes | Name shown in the template picker, e.g. `Wisconsin (DNR)`. |
| `state` | no | Two-letter state code; new dams in this state get this template. |
| `title` | yes | Document title on the cover. |
| `agency.name` / `agency.short` | yes | Reviewing agency. `{agency}` in responsibility parties is replaced by `agency.name`. |
| `regulation` | no | The rule that requires the plan, printed on the cover. |
| `state_id_label` | no | Label for the state's dam number, e.g. `Dam Key Sequence Number (DKSN)`. |
| `source.title` / `source.url` | no | The official template this file follows. |
| `review_status` | no | `guidance`, `verified` or `unverified`. Unverified templates show a notice in the app. |
| `review_note` | no | Shown with the notice and on the settings page. |
| `requirements.contact_verification_months` | no | How often contacts confirm (default 12). |
| `requirements.annual_review` | no | Whether an annual review is required. |
| `requirements.plan_update_years` | no | Full update interval, if the state sets one. |
| `requirements.exercises` | no | List of `{kind, every_years, label}`. `kind` is `orientation`, `drill`, `tabletop`, `functional` or `full_scale`. Damready schedules each, and the plan's readiness checks them. A completed exercise of a bigger kind counts for a smaller one. |
| `levels` | yes | `code` (severity), `name`, `short`, `guidance_label`, `color`, `summary`, `description`, `default_actions`. |
| `conditions` | yes | The guidance table: `{event, situations: [{level, text}]}`, in the state's order. |
| `response_steps` | no | The steps chart printed with the guidance table, `{title, text}`. |
| `responsibilities` | no | `{party, category, duties}` per party. |
| `signatories` | no | Who signs the approval or concurrence page: `{party, required}`. Defaults to the responsibility parties. |
| `agency_contacts` | no | Numbers the official template prints: `{name, agency, category, phone, phone_secondary, notes, available_24h}`. Offered on the Contacts page and printed by the `contacts` block. Never copy personal numbers of named staff. |
| `holders_default` | no | Plan holders printed when the plan has none recorded yet. |
| `termination.default` | no | Default termination and follow-up text. |
| `preventive_actions` | no | `{event, actions}` emergency measures, printed by the `preventive_actions` block. |
| `glossary` / `acronyms` | no | `{term, definition}` lists for the `glossary` block. |
| `forms` | no | Fill-in tables by id: `{intro, columns, rows, blank_rows, signatures}`. `rows` are labels in the first column. |
| `call_trees` | no | Starter flowchart per level code, as nested `{category, children}` using the contact categories below. Missing roles are skipped and their children kept. `downstream` and `utility` add every matching contact. |
| `sections` | yes | Ordered plan sections (below). |

Contact categories: `owner`, `operator`, `engineer`, `emergency_911`, `local_ema`, `state_ema`,
`state_dam_safety`, `nws`, `law_enforcement`, `downstream`, `utility`, `contractor`, `other`.

## Sections

Each section is `{id, title, block, number, default, subsection, options}`:

- `number` is printed as written before the title (`"I."`, `"2.5.1"`, `"Section 4:"`).
- `subsection: true` continues on the same page with a smaller heading; otherwise the section starts a page.
- `default` is the starting text of `text` sections. Owners edit it on the Plan text page. `{dam}` becomes
  the dam name; write `[brackets]` for what the owner must fill in.
- `options` configure the block (table below). Every block accepts `show_heading: false`, for a block that
  continues the section above it.

| Block | Renders | Options |
| --- | --- | --- |
| `cover` | Cover with the 911 banner, dam facts and level legend. | |
| `toc` | Contents with page numbers; subsections indented. | |
| `signatures` | Approval or concurrence page from `signatories`; `default` is the intro text. | |
| `text` | Editable text. | `heading_only: true` for a parent heading with no text |
| `location_map` | Close-up map of the dam with access notes. | |
| `dam_description` | Dam facts, description and directions. | `table`, `description`, `directions` |
| `responsibilities` | Duties by party. | `number_prefix` (e.g. `"2.5."`), `number_start` |
| `detection` | Level definitions, guidance table and steps chart. | `intro`, `levels`, `table`, `steps` |
| `actions` | Each level's actions (editable per plan). | |
| `preventive_actions` | Emergency measures by problem. | |
| `notification` | Call scripts per level. | |
| `termination` | Termination text and follow-up form. | `form` |
| `flowcharts` | One landscape page per level. | |
| `inundation` | Flood map, scenarios and at-risk table. | `map`, `scenarios`, `table` |
| `at_risk` | Affected properties with contacts. | `critical_column` |
| `contacts` | Contact directory and the state's numbers. | `agency_numbers` |
| `plan_holders` | Distribution list. | `intro` |
| `form` | A fill-in table from `forms`. | `form` (the form id, required) |
| `glossary` | Glossary, with acronyms first if asked. | `acronyms` |
| `maintenance` | Review, verification and exercise schedule. | |
| `records` | Annual reviews, contact verification and exercise log kept by Damready. | |
| `revisions` | Record of revisions. | `style`: `default`, `sent_to_holders` (WI Appendix G), `record_of_changes` (RI Appendix N) |

Every template needs a `flowcharts` section and an `imminent` level.

## Adding or verifying a state

1. Get the state's official EAP template and note its section order, numbering and headings; the names,
   numbering and definitions of its emergency levels; its guidance table row by row; who signs; its
   appendices and forms; the agency numbers it prints; and how often contacts are verified and the plan
   exercised.
2. Copy `wi.yaml` or `ri.yaml` to `xx.yaml`. Map each level to its severity code, in the state's order.
3. List the sections in the state's order, using `text` sections with faithful default wording, `form`
   sections for blank charts, and the data blocks for everything Damready can fill in.
4. Render it: `python manage.py seed_demo`, set the demo plan to your template on its Settings page, then
   `python manage.py export_plan --demo --out /tmp/out` and compare the PDF with the official template page
   by page.
5. Add a test pinning the structure (see `tests/test_state_templates.py`), set `review_status: verified`
   with the date in the file's header comment, and run `pytest`.
6. Open a pull request linking the official template.
