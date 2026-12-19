# The Politics of Power

A data dashboard on who permits energy projects in Britain. Live at https://lucyfionashaw.github.io/uk-energy-devolution/

## What it is

Planning records from the **Renewable Energy Planning Database (REPD)**, joined to the **political control of each deciding local authority** (1973–2026). The extract in use is set in one place, `analysis/repd_records.py`; every page labels itself from the data.

| Page | Contents |
|------|----------|
| `index.html` | The planning funnel (application → decision → built → operational) and the project map. |
| `technology.html` | Applications by technology, who applies, approval rates. |
| `speed.html` | Stage durations, how often a council sees a major application, the pending queue. |
| `politics.html` | Outcomes by the party controlling the council on the decision date. |

## Refreshing to a new REPD extract

1. Put the CSV in `data/raw/` and point `RAW` in `analysis/repd_records.py` at it (the only place the file is named).
2. Run the generators, then the bundler (needs `pandas`, `pyproj`, `openpyxl`):

```
export P1_REF=2026-09-30        # last day of the extract's quarter: dates the "how long pending" bands
for s in build_map_flow build_flow_cells build_approvals_year build_apps_tech build_gantt \
         build_ownership build_lpa_rate build_phase4_party build_phase1_data build_export; do
  python3 analysis/$s.py
done
python3 analysis/build_data_js.py
```

`data.js` is generated; never hand-edit it. Figures quoted in page text are computed from `data.js` in the browser, except the DUKES table 6.2 installed-capacity figure (`DUKES_RENEWABLE_GW` in `index.html`).

## Reproducing phase 1

`analysis/build_phase1_data.py` produces `phase1_data.json` and `phase1b_data.json` (technology and speed pages). It replaces a computation whose code was never committed. Run as below it reproduces the Q1 2026 JSON originally published, field for field (one median in an unused table differs by 0.1 month):

```
REPD_CSV=data/raw/REPD_publication_Q1_2026.csv P1_DEDUP=0 P1_REF=2026-03-31 python3 analysis/build_phase1_data.py
```

In normal use it counts distinct projects (resubmitted applications merged), like the rest of the site. The approval-by-year series counts first-instance decisions on every application; definitions are in the script's docstring.

`build_phase1.py`, `build_phase1b.py`, `build_phase2*.py` and `build_phase3*.py` only render the offline Excel workbook from JSON. The phase 2 and phase 3 JSON files are the superseded party analysis (control attributed to today's party); no page uses them and they are no longer bundled into `data.js`.

## Data sources

- [Renewable Energy Planning Database](https://www.gov.uk/government/publications/renewable-energy-planning-database-monthly-extract), DESNZ
- [Open Council Data UK](http://opencouncildata.co.uk/): council control, 1973–2026
- [ONS Standard Area Measurements](https://geoportal.statistics.gov.uk/): council land areas
- [DUKES table 6.2](https://www.gov.uk/government/statistics/renewable-sources-of-energy-chapter-6-digest-of-united-kingdom-energy-statistics-dukes): UK installed renewable capacity

## Caveats

- Approval rates are calculated on **decided** applications only.
- Northern Ireland councils are not matched to the GB party-control dataset, so NI sits outside the party analysis (but is included in the four-nations comparisons).
- The Westminster-alignment cut is **descriptive, not causal** — it overlaps heavily with the 2015–2023 Conservative onshore-wind moratorium.
