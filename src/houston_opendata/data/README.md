# Data

## houston_zip_centroids.csv

The 118 ZIP codes that are fully or partially within the City of Houston, each with a representative center point. The weather and air quality tools use it to turn a ZIP code into a location.

| Column | Meaning |
|---|---|
| `zip` | 5-digit ZIP code (stored as text) |
| `lat` | Latitude of the ZIP's internal point |
| `lon` | Longitude of the ZIP's internal point |

**Sources**
- ZIP list: City of Houston Open Data Portal: "ZIP codes fully within City of Houston" (50) and "ZIP codes partially within City of Houston" (68), combined.
- Center points: U.S. Census Bureau, 2026 ZCTA Gazetteer file (`INTPTLAT`, `INTPTLONG`).

ZCTAs are the Census Bureau's approximations of USPS ZIP code areas. The points are good for finding the nearest weather grid or air quality reporting area. They aren't exact ZIP boundaries.

## houston_forms_catalog.csv, form_intents.json, department_contacts.csv

Used by `houston_find_form` (Ask Houston).

- `houston_forms_catalog.csv`: 70 Planning and Development and Office of Business Opportunity (OBO) forms, guides and applications, one row per `catalog_id`. Built from the consolidated Planning and OBO catalog. Every link was checked against its source page on 2026-12-09 (`link_check`, `link_checked`). Two Planning checklists have no published link and become referrals.
- `form_intents.json`: reviewed questions that keywords can't settle, such as "split my lot", each with one clarifying question and the answers it leads to.
- `department_contacts.csv`: each department's public referral contact, with the City page it came from.

**Sources:** https://www.houstontx.gov/planning/forms, https://www.houstontx.gov/obo/certification-apps-and-forms, https://houstontx.gov/obo/documents-and-forms

**Refresh:** reopen each source page, update changed links and set `link_checked`, then run the tests.

## ssa_texas_baby_names.csv.gz and ssa_texas_baby_names.meta.json

Used by `houston_lookup_baby_names` (Ask Houston+). Texas baby names by year and SSA sex category, from TX.TXT in the Social Security Administration's state-specific download. Columns: `name`, `birth_year`, `sex` (F or M, as SSA publishes it), `count`. The metadata file records the SSA release, years covered, the input file's SHA-256 and the extraction date.

**Source:** https://www.ssa.gov/OACT/babynames/limits.html (State-specific data, `namesbystate.zip`)

**Build or refresh** (once a year, after SSA's release):

```bash
uv run python scripts/extract_ssa_texas.py namesbystate.zip --release "<release shown on the SSA page>"
```

SSA does not publish a state count for a name below its privacy threshold; the tool shows those years as unavailable, never zero. Until these files are committed, the tool says the data isn't loaded.

## Read live, not stored here

- City Administrative Policies (`houston_find_policy`): https://houstontx.gov/policies/administrative-policies and each policy's PDF.
- TDLR All Licenses (`houston_find_state_licenses`): Texas Open Data Portal dataset 7358-krk7, https://data.texas.gov/Business/TDLR-All-Licenses/7358-krk7. Queried through the portal's API, https://data.texas.gov/resource/7358-krk7.json. The column names the tool uses (`license_type`, `license_number`, `business_name`, `business_city_state_zip`, `license_expiration_date_mmddccyy`) are checked against the portal's data dictionary, https://data.texas.gov/api/views/7358-krk7.json, before the first query.
