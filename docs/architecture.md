# Architecture

Damready is a server-rendered Django application on PostGIS, with two small JavaScript tools (the flood map
editor and the flowchart builder) and a PDF pipeline.

## Apps

| App | Models | Responsibility |
| --- | --- | --- |
| `core` | `Organization`, `Membership` | Accounts, roles (admin, editor, viewer), dashboard, health check, demo data. |
| `dams` | `NIDDam`, `County`, `Dam` | NID import and search, county boundaries, the owner's dam record. |
| `plans` | `EmergencyActionPlan`, `Contact`, `CallTreeNode`, `PlanHolder`, `PlanRevision` | Plan content, contacts, flowcharts, state templates, readiness, publishing. |
| `inundation` | `InundationMap`, `AtRiskFeature` | Flood boundary import, homes and roads at risk, downstream counties. |
| `upkeep` | `ContactConfirmation`, `Exercise`, `AnnualReview` | Yearly confirmations, exercise scheduling and reminders, review records. |
| `documents` | none | Flowchart SVG, static maps, PDF rendering and export. |

## Key decisions

- **NID rows are reference data.** `NIDDam` is replaced by each import; choosing a dam copies its values into
  the owner's `Dam`, which the owner can correct. "Refresh from NID" re-copies inventory values but keeps the
  owner's directions and description.
- **Contacts belong to the organization**, not to one plan, so an owner with several dams confirms each
  person once a year.
- **Flowcharts are trees.** `CallTreeNode.parent` is the person who makes the call; `position` is the
  calling order among siblings. Each contact appears at most once per level. The tree is saved as a whole
  (`plans/calltree.py`) after validation (organization, duplicates, depth, size).
- **State templates are YAML.** `plans/state_template.py` loads, merges (`extends`) and validates them once
  per process. Plans store the template code plus only the text the owner changed, so template improvements
  reach existing plans.
- **One renderer for screen and paper.** `documents/flowchart.py` lays out the tree (a tidy tree, with long
  lists of leaves stacked vertically to keep charts narrow) and emits SVG used in the builder preview and in
  the PDF. `documents/staticmap.py` draws the flood map for PDFs with Pillow, using cached basemap tiles when
  available.
- **Publishing freezes a revision.** Publishing increments the version, stores a PDF snapshot in
  `PlanRevision`, activates the plan and starts upkeep for it.
- **Upkeep is a daily idempotent job.** `upkeep/services.run_upkeep` can run any number of times a day.
  Confirmation links are random UUIDs, single use, and expire after 60 days.

## Request flow for the PDF

```mermaid
sequenceDiagram
  participant U as Owner
  participant V as documents.views
  participant P as documents.pdf
  participant T as Django templates
  participant W as WeasyPrint
  U->>V: GET /plans/1/eap.pdf
  V->>P: render_plan_pdf(plan)
  P->>P: flowchart SVG per level, static map PNG
  P->>T: documents/plan.html + blocks per template section
  T-->>P: HTML
  P->>W: write_pdf()
  W-->>V: PDF bytes
  V-->>U: application/pdf
```
