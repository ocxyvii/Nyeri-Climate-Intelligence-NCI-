# Navigation and roles

## Navigation model

`lib/navigation.ts` is the single registry. Groups reflect the question a user
is asking, not the internal stage that produced the data.

| Group | Item | Route | Audience |
| --- | --- | --- | --- |
| Observe | Overview | `/` | Public, all |
| | Climate map | `/map` | Public, all |
| | Rainfall | `/rainfall` | Public, farmers, analysts |
| | Temperature | `/temperature` | Public, analysts |
| | Drought | `/drought` | Public, county, analysts |
| | Agriculture | `/agriculture` | Farmers, extension, county |
| | Environment | `/environment` | Researchers, county |
| Decide | Early warnings | `/warnings` | Public read; operators elsewhere |
| | Climate risk | `/risk` | County, analysts, researchers |
| | Predictive intelligence | `/predictions` | Analysts, researchers |
| | Institutional workspace | `/institutional` | County officers (proposed) |
| Evidence | Reports & exports | `/reports` | County, researchers |
| | Data & methods | `/data` | Researchers, technical |
| | Advanced analytics | `/analytics` | Analysts |
| | About NCI | `/about` | Everyone |

Every item resolves to a working page. There are no placeholder links and no
duplicate pages: rainfall, temperature and drought each have one workspace.

## Proposed roles

| Role | Intended access |
| --- | --- |
| Public user | Overview, map, rainfall, temperature, drought, agriculture, environment, about, reviewed alerts |
| Farmer / agricultural stakeholder | Public plus the agriculture workspace and seasonal reports |
| Researcher | Public plus data register, methodology, advanced analytics, CSV/GeoJSON exports |
| County officer | Public plus institutional comparisons and county briefs |
| Climate analyst | Researcher access plus risk evidence and model evaluation detail |
| Alert reviewer | Review queue, approve/reject, audit read |
| Alert approver | Publish, expire, cancel; cannot be the creator |
| Data administrator | Dataset and processing metadata; no climate value editing |
| System administrator | Configuration, roles, model deployment after approval |

## What is actually enforced

Honest state of this deployment:

* **No authentication is configured.** Supabase environment values are empty, no
  sign-in screen exists and no session or role claim is issued.
* **No page is restricted by role.** All pages display the same public analytical
  results. No restricted dataset exists to protect.
* **Navigation is not used as security.** The interface does not hide privileged
  features because none are exposed in the browser.
* **Service-level gates are real and independent of the UI:**
  * alert transition requires `X-NCI-Operator-Key` matching
    `NCI_RISK_REVIEWER_KEY` or `NCI_RISK_APPROVER_KEY`;
  * alert audit and performance reads are operator-gated;
  * the Next.js risk proxy has no transitions path at all;
  * RLS grants public select only on reviewed alerts and public views; no write
    policy exists for `anon` or `authenticated`;
  * model approval requires `approved_by`/`approved_at` at the database level.

Therefore an unauthenticated visitor cannot approve an alert, publish a warning,
train a model, change a threshold or read restricted data through a direct API
call. They can read everything that is already public.

## What must be built before institution-only data

1. Enable Supabase Auth and a sign-in route.
2. Add a `profiles`/role claim mapping to the roles above.
3. Enforce route access in middleware **and** in every API proxy, not by hiding
   links.
4. Add RLS policies for any restricted dataset, scoped to the authenticated
   subject.
5. Add an audit table for institutional reads of restricted data.
6. Add an alert review UI that calls the operator route through a server action
   holding the credential — never by shipping the key to the browser.

Until then the institutional workspace is explicitly labelled
"Access control pending" and contains no privileged content.

## Administrator experience

No administrative management page is provided. The backend has no user
management, ingestion trigger or configuration endpoint exposed to the app, so a
control panel would be non-functional. The operational state that does exist —
dataset acquisition, coverage, freshness, model status, alert gate — is surfaced
read-only in `/data` and `/warnings`.
