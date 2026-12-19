#!/usr/bin/env python3
"""Phase 4 — planning outcomes by the council party IN CONTROL AT THE TIME OF THE DECISION.

Earlier work (phase 3 land density) attributed *cumulative* approvals to *today's*
controlling party, which credits e.g. Reform with pipelines approved years before it
won the council. This script instead joins every decided local-route project to whoever
controlled its planning authority on the DATE THE DECISION WAS MADE.

Crucially, control is matched at the decision *date*, not just the year. UK local
elections are held in early May, so a permit granted in (say) February 2025 was decided
under the OLD administration even if a new party won that May. Bucketing by year alone
hands the whole year's permits to the post-election winner — which massively over-credits
a surging party (it inflated Reform's approved capacity ~10x). We treat decisions from
June onward as under that year's (post-election) control, and Jan–May as under the
previous year's control.

The controlling-party series itself is legitimate open data — Open Council Data UK,
"largest party by seats" each year. The fix here is purely temporal attribution, not the
source.

Reports, by the party in control at the decision date:
  - approval rate, capacity approved (MW), median months application->decision
  - land density over 2015-2025: MW approved per km2 of land controlled, per year
    (numerator credited at the permit date; denominator = land-years that party actually
    governed, using ONS Standard Area Measurement lower-tier (LAD) land areas).

Inputs  (data/raw):  the REPD extract (see repd_records.py), history1973-2015.csv,
                     history2016-26.csv, SAM_LAD_DEC_2018_UK.csv
Output  (data/processed/phase4_party.json)  ->  wired into data.js as window.PHASE4_PARTY

GB local route only — Northern Ireland is not in the GB composition files. National /
strategic-route projects (Scottish Government S36, Welsh Government NSIP, Planning
Inspectorate, Marine Scotland) have no local council and fall out of the join.
"""
import csv, re, json, pathlib, datetime
from collections import defaultdict
from statistics import median

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "phase4_party.json"

LAND_WINDOW = range(2010, 2026)  # 2010..2025: the grid-scale renewable era. Earlier years are
                                # negligible in volume and predate stable (post-2009) council
                                # boundaries, so the 2018 land file matches them poorly. 2026 omitted (partial).

# Council control now comes from the shared module, which reads the `majority` (control)
# column rather than largest-party-by-seats — see analysis/council_control.py.
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from council_control import norm, take_office, control_in_year, control_at
import geo_resolve as G
control_at_decision = control_at

# National government on a given date (for the Westminster-alignment cut). Con-led
# 2010-15 coalition counts as Con. Dates: Major->Blair May 1997, Brown->Cameron May 2010,
# Sunak->Starmer Jul 2024.
NAT_CHANGES = [
    (datetime.date(1, 1, 1), "Con"),
    (datetime.date(1997, 5, 2), "Lab"),
    (datetime.date(2010, 5, 11), "Con"),
    (datetime.date(2024, 7, 5), "Lab"),
]
def national_at(d):
    party = NAT_CHANGES[0][1]
    for start, p in NAT_CHANGES:
        if d >= start: party = p
    return party

# ---- ONS land area (lower-tier LADs), km2, by normalised name ----
# GB only: exclude Northern Ireland — NI is not part of the GB party comparison, and its
# councils would otherwise pile into the "Other/Ind" bucket. Land areas (incl. the summed
# new-unitary areas) and NI membership come from the shared geo_resolve module.
landKm2 = {n: a for n, a in G._land.items() if n not in G.NI_LADS}

def parse_date(d):
    d = d.strip()
    try:
        dd, mm, yy = d.split("/")
        return datetime.date(int(yy), int(mm), int(dd))
    except (ValueError, IndexError):
        return None

def months_between(sub, dec):
    if sub is None or dec is None: return None
    return (dec.year - sub.year) * 12 + (dec.month - sub.month) + (dec.day - sub.day) / 30.0

GRANT_ST = {"Awaiting Construction", "Under Construction", "Operational", "Decommissioned",
            "Planning Permission Expired", "Application Granted"}
REFUSE_ST = {"Application Refused", "Appeal Refused"}
GRANT_DATES = ["Planning Permission  Granted", "Appeal Granted", "Secretary of State - Granted"]
REFUSE_DATES = ["Planning Permission Refused", "Appeal Refused", "Secretary of State - Refusal"]

def gr_node():
    return {"n": 0, "granted": 0, "refused": 0, "grantedCap": 0.0, "months": []}
agg = defaultdict(gr_node)                       # by party (all tech)
byTech = {"Wind Onshore": defaultdict(gr_node),  # by party, per contested/uncontested tech
          "Solar Photovoltaics": defaultdict(gr_node),
          "Battery": defaultdict(gr_node)}
align = {"aligned": gr_node(), "misaligned": gr_node()}            # council party vs Westminster
alignOnshore = {"aligned": gr_node(), "misaligned": gr_node()}
landApprovedMW = defaultdict(float)   # numerator: MW granted in-window, in a LAD, at permit-date control
natScotMW = 0.0                       # land-based Scottish capacity consented NATIONALLY (Scottish Ministers)
matched = unmatched = 0
import repd_records as R
for r in R.live():                       # de-duplicated: one row per physical project
    st = r["Development Status (short)"]
    if st in GRANT_ST: outcome = "granted"
    elif st in REFUSE_ST: outcome = "refused"
    else: continue
    dec = next((r[c].strip() for c in (GRANT_DATES if outcome == "granted" else REFUSE_DATES) if r[c].strip()), "")
    d = parse_date(dec)
    if d is None: continue
    # The named planning authority is the authority; control read at the decision date.
    auth, route, _note = G.resolve(r["Planning Authority"], r["Country"])
    # National-route Scottish onshore wind + solar (the land-based renewables Scottish Ministers,
    # not councils, consent) — used for the "Scotland, national route" marker on the land scatter.
    if (route == "National" and outcome == "granted" and r["Country"].strip() == "Scotland"
            and r["Technology Type"].strip() in ("Wind Onshore", "Solar Photovoltaics")
            and d.year in LAND_WINDOW):
        try: natScotMW += float(r["Installed Capacity (MWelec)"] or 0)
        except ValueError: pass
    party = control_at(auth, d) if auth else None
    if not party:
        unmatched += 1
        continue
    matched += 1
    try: cap = float(r["Installed Capacity (MWelec)"] or 0)
    except ValueError: cap = 0.0
    tech = r["Technology Type"]

    def tally(node):
        node["n"] += 1
        node[outcome] += 1
        if outcome == "granted": node["grantedCap"] += cap

    tally(agg[party])
    if tech in byTech: tally(byTech[tech][party])
    # Westminster alignment (GB mainstream parties only; the question is council==national)
    if party in ("Con", "Lab"):
        key = "aligned" if party == national_at(d) else "misaligned"
        tally(align[key])
        if tech == "Wind Onshore": tally(alignOnshore[key])

    if outcome == "granted" and d.year in LAND_WINDOW and auth in landKm2:
        landApprovedMW[party] += cap
    sub = R.original_submission(r)   # original application date (true time-to-decide)
    if sub:
        m = months_between(sub, d)
        if m is not None and 0 <= m < 360: agg[party]["months"].append(m)

# ---- land-years controlled per party over the window (lower-tier LADs only) ----
# Election years split fractionally at take-office, so a council that flips in May is
# credited to the old party for ~Jan-May and the new party for the rest of the year.
landYears = defaultdict(float)  # km2 * years
nYears = len(LAND_WINDOW)
for lad, area in landKm2.items():
    for y in LAND_WINDOW:
        cur = control_in_year(lad, y)
        if not cur: continue
        prev = control_in_year(lad, y - 1)
        if prev and prev != cur:
            frac_before = (take_office(y) - datetime.date(y, 1, 1)).days / 365.0
            landYears[prev] += area * frac_before
            landYears[cur] += area * (1 - frac_before)
        else:
            landYears[cur] += area

def rate(node):
    d = node["granted"] + node["refused"]
    return round(100 * node["granted"] / d, 1) if d else None

ORDER = ["Con", "Lab", "LibDem", "SNP", "Plaid", "Green", "Reform", "Other/Ind", "Nationalist (pre-2007)"]
def party_block(source, with_extras=False):
    out = {}
    for p in ORDER:
        a = source.get(p)
        if not a or (a["granted"] + a["refused"]) == 0: continue
        block = {"n": a["n"], "granted": a["granted"], "refused": a["refused"],
                 "approvalRate": rate(a), "approvedMW": round(a["grantedCap"])}
        if with_extras:
            ly = landYears.get(p, 0.0)
            block.update({
                "medMonthsToDecision": round(median(a["months"]), 1) if a["months"] else None,
                "nTimed": len(a["months"]),
                "landApprovedMW": round(landApprovedMW.get(p, 0.0)),
                "avgLandKm2": round(ly / nYears),
                "mwPerKm2PerYr": round(landApprovedMW.get(p, 0.0) / ly, 4) if ly else None,
            })
        out[p] = block
    return out

def align_block(src):
    return {k: {"n": v["n"], "granted": v["granted"], "refused": v["refused"], "approvalRate": rate(v)}
            for k, v in src.items()}

out = {
    "note": ("Everything on the politics page from one join: council party in control ON "
             "THE DECISION DATE (decisions before the May take-office date fall under the "
             "pre-election administration). GB local route only. Land density: 2015-2025, "
             "lower-tier (LAD) geography, land-years split fractionally at election dates."),
    "landWindow": f"{LAND_WINDOW.start}-{LAND_WINDOW.stop - 1}",
    "matchedDecided": matched, "unmatchedDecided": unmatched,
    "byParty": party_block(agg, with_extras=True),
    "byPartyOnshore": party_block(byTech["Wind Onshore"]),
    "byPartySolar": party_block(byTech["Solar Photovoltaics"]),
    "byPartyBattery": party_block(byTech["Battery"]),
    "align": align_block(align),
    "alignOnshore": align_block(alignOnshore),
}

# ---- national-route Scotland marker for the land scatter ----
# Scottish Ministers (not councils) consent Scotland's big onshore wind + solar. Plot that
# capacity against Scotland's total land, to sit alongside the council-party points.
scotLandKm2 = 0.0
for r in csv.DictReader(open(RAW / "SAM_LAD_DEC_2018_UK.csv", encoding="utf-8-sig")):
    if (r.get("LAD18CD") or "").startswith("S"):
        try: scotLandKm2 += float(r["AREALHECT"]) / 100.0
        except (ValueError, KeyError): pass
out["nationalScotland"] = {
    "label": "Scotland — national route",
    "landApprovedMW": round(natScotMW),
    "avgLandKm2": round(scotLandKm2),
    "note": "Onshore wind + solar granted via the national route (Scottish Ministers), 2010-2025.",
}

OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
print("national Scotland (onshore+solar, national route):", out["nationalScotland"])
print(f"matched={matched} unmatched={unmatched} -> {OUT}")
for p, v in out["byParty"].items():
    print(f"  {p:24s} n={v['n']:5d} appr={v['approvalRate']:5.1f}% MW={v['approvedMW']:7d} "
          f"med={v['medMonthsToDecision']}mo  land:{v['landApprovedMW']:6d}MW/{v['avgLandKm2']:6d}km2 "
          f"={v['mwPerKm2PerYr']}")
print("onshore by party:", {p: v["approvalRate"] for p, v in out["byPartyOnshore"].items()})
print("align:", {k: v["approvalRate"] for k, v in out["align"].items()},
      "| onshore:", {k: v["approvalRate"] for k, v in out["alignOnshore"].items()})
