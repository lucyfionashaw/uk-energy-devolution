#!/usr/bin/env python3
"""Generator for the PHASE1 + PHASE1B data blocks (technology and speed pages).

Background: the original phase1/phase1b JSON was computed in an earlier session and only
the Excel renderers (build_phase1.py, build_phase1b.py) were committed, so these blocks
could not be refreshed. This script reconstructs that computation.

Validation: with P1_DEDUP=0 against the Q1 2026 extract it reproduces the committed Q1
JSON (see README, "Reproducing phase 1"). In production (default) the project funnel is
de-duplicated to distinct projects via repd_records, so these pages count the same
projects as the overview funnel instead of counting resubmitted applications twice.

Definitions (as the original, and as build_map_flow.py / build_flow_cells.py):
  granted    grant date present, or status Awaiting Construction / Under Construction /
             Operational / Planning Permission Expired / Decommissioned
  built      construction date present, or status Under Construction / Operational / Decommissioned
  op         operational date present, or status Operational / Decommissioned
  refused    status Application Refused / Appeal Refused / Secretary of State Refusal
  pending    status Application Submitted / Appeal Lodged
  approval   granted / (granted + refused)
  national   national consenting body (geo_resolve), except Northern Ireland, which keeps
             its own route
  by-year    FIRST-INSTANCE decisions: a record with a "Planning Permission Granted" date
             counts as a grant in that year, one with a "Planning Permission Refused" date
             as a refusal, whatever happened to it later. Counted on every application
             (resubmissions are separate decisions).
  months     days / 30.4375

Env:
  REPD_CSV   extract path (default: the one set in repd_records.py)
  P1_DEDUP   "1" (default) distinct projects; "0" every row (Q1 validation)
  P1_REF     YYYY-MM-DD reference date for the "how long pending" bands (default: today).
             Use the extract's own date so the bands do not drift with the build date.

Outputs: data/processed/phase1_data.json, data/processed/phase1b_data.json
Run:     P1_REF=2026-09-30 python3 analysis/build_phase1_data.py   (then build_data_js.py)
"""
import os, sys, json, pathlib, datetime
from statistics import median
from collections import defaultdict, Counter

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
PROC = ROOT / "data" / "processed"
sys.path.insert(0, str(HERE))
import repd_records as R
import geo_resolve as G

if os.environ.get("REPD_CSV"):
    R.RAW = pathlib.Path(os.environ["REPD_CSV"])
DEDUP = os.environ.get("P1_DEDUP", "1") != "0"
REF = (datetime.date.fromisoformat(os.environ["P1_REF"])
       if os.environ.get("P1_REF") else datetime.date.today())

SUB = "Planning Application Submitted"
GCOL, RCOL = "Planning Permission  Granted", "Planning Permission Refused"
UCOL, OCOL = "Under Construction", "Operational"
CAPC, TECHC, CTRYC, AUTHC = "Installed Capacity (MWelec)", "Technology Type", "Country", "Planning Authority"
GRANT_ST = {"Awaiting Construction", "Under Construction", "Operational",
            "Planning Permission Expired", "Decommissioned"}
BUILT_ST = {"Under Construction", "Operational", "Decommissioned"}
OP_ST = {"Operational", "Decommissioned"}
REF_ST = {"Application Refused", "Appeal Refused", "Secretary of State Refusal"}
WDR_ST = {"Application Withdrawn", "Appeal Withdrawn"}
PEND_ST = {"Application Submitted", "Appeal Lodged"}
MIN_N_DURATIONS, MIN_N_DECISION, MIN_N_ROUTE = 15, 40, 10   # small-sample cut-offs for the tables

has = lambda x: bool((x or "").strip())
def num(x):
    x = (x or "").strip().replace(",", "")
    try: return float(x)
    except ValueError: return 0.0
def rnd(x): return int(x + 0.5)                 # round half up
def pdate(s):
    s = (s or "").strip()
    try:
        d, m, y = s.split("/"); return datetime.date(int(y), int(m), int(d))
    except (ValueError, IndexError): return None
def months(a, b): return (b - a).days / 30.4375
S = lambda r: r["Development Status (short)"].strip()
tech = lambda r: r[TECHC].strip()
ctry = lambda r: (r[CTRYC] or "").strip()

def granted(r): return has(r[GCOL]) or S(r) in GRANT_ST
def built(r):   return has(r[UCOL]) or S(r) in BUILT_ST
def oper(r):    return pdate(r[OCOL]) is not None or S(r) in OP_ST
def decom(r):   return S(r) == "Decommissioned"
def refused(r): return S(r) in REF_ST
def pending(r): return S(r) in PEND_ST
def national(r):
    return G.resolve(r[AUTHC], r.get(CTRYC))[1] == "National" and ctry(r) != "Northern Ireland"
cap_of = lambda rows: rnd(sum(num(r[CAPC]) for r in rows))

R.load()
allrows = list(R._rows)
scope = R.live() if DEDUP else allrows          # project-level tables

# ------------------------------------------------------------------ funnel
def funnel(rows):
    pick = lambda f: [r for r in rows if f(r)]
    g, rf, pe = pick(granted), pick(refused), pick(pending)
    b, o = pick(built), pick(oper)
    w = pick(lambda r: S(r) in WDR_ST)
    out = {"n": len(rows), "cap": cap_of(rows),
           "granted": len(g), "grantedCap": cap_of(g),
           "built": len(b), "builtCap": cap_of(b),
           "op": len(o), "opCap": cap_of(o),
           "decom": sum(decom(r) for r in rows),
           "refused": len(rf), "refusedCap": cap_of(rf),
           "withdrawn": len(w), "withdrawnCap": cap_of(w),
           "abandoned": sum(S(r) == "Abandoned" for r in rows),
           "expired": sum(S(r) == "Planning Permission Expired" for r in rows),
           "pending": len(pe), "pendingCap": cap_of(pe),
           "national": sum(national(r) for r in rows)}
    dec = out["granted"] + out["refused"]
    out["approvalRatePct"] = round(100 * out["granted"] / dec, 1) if dec else 0
    out["nationalPct"] = round(100 * out["national"] / out["n"], 1) if out["n"] else 0
    return out

byTech, byCtry = defaultdict(list), defaultdict(list)
for r in scope:
    byTech[tech(r)].append(r); byCtry[ctry(r)].append(r)
ORDER_C = ["England", "Scotland", "Wales", "Northern Ireland"]
overall = funnel(scope)
funnelTech = sorted(({"tech": t, **funnel(rs)} for t, rs in byTech.items()), key=lambda d: -d["n"])
funnelCountry = [{"country": c, **funnel(byCtry[c])} for c in ORDER_C if c in byCtry]

# ------------------------------------------------------------------ durations (survivor-based)
def med(rows, ca, cb):
    xs = [months(pdate(r[ca]), pdate(r[cb])) for r in rows if pdate(r[ca]) and pdate(r[cb])]
    xs = [x for x in xs if x >= 0]
    return (int(median(xs) * 10 + 0.5) / 10 if xs else None), len(xs)
durations = []
for t, rs in byTech.items():
    m_ag, n_ag = med(rs, SUB, GCOL)
    if n_ag < MIN_N_DURATIONS: continue
    durations.append({"tech": t, "nAppToGrant": n_ag, "medAppToGrant": m_ag,
                      "medGrantToConstr": med(rs, GCOL, UCOL)[0],
                      "medConstrToOp": med(rs, UCOL, OCOL)[0],
                      "medAppToOp": med(rs, SUB, OCOL)[0]})
durations.sort(key=lambda d: -d["medAppToGrant"])

# ------------------------------------------------------------------ pending: how long waiting
def wait_years(r):
    s = pdate(r[SUB])
    return None if s is None else (REF - s).days / 365.25
def band_table(bands):
    acc = {lab: [0, 0.0] for lab, _, _ in bands}
    for r in scope:
        if not pending(r): continue
        w = wait_years(r)
        if w is None: continue
        for lab, lo, hi in bands:
            if lo <= w < hi:
                acc[lab][0] += 1; acc[lab][1] += num(r[CAPC]); break
    return {lab: {"n": n, "cap": rnd(c)} for lab, (n, c) in acc.items()}
pendingAging = band_table([("5+ yrs", 5, 1e9), ("3-5 yrs", 3, 5), ("2-3 yrs", 2, 3),
                           ("1-2 yrs", 1, 2), ("<1 yr", -1e9, 1)])
pendingBands = band_table([("<4 mo (within statutory)", -1e9, 1 / 3), ("4-12 mo", 1 / 3, 1),
                           ("1-2 yrs", 1, 2), ("2-3 yrs", 2, 3), ("3-5 yrs", 3, 5), ("5+ yrs", 5, 1e9)])

# ------------------------------------------------------------------ year series (every application)
def dec_year_series(rows, only_tech=None):
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        if only_tech and tech(r) != only_tech: continue
        d = pdate(r[GCOL])
        if d: by[d.year][0] += 1
        d = pdate(r[RCOL])
        if d: by[d.year][1] += 1
    return [{"year": y, "granted": g, "refused": rf,
             "approvalPct": round(100 * g / (g + rf), 1) if g + rf else 0}
            for y, (g, rf) in sorted(by.items()) if y >= 2008]
approvalOverallByYear = dec_year_series(allrows)
approvalOnshoreByYear = dec_year_series(allrows, "Wind Onshore")

BUCKET = {"Solar Photovoltaics": "Solar", "Wind Onshore": "OnshoreWind",
          "Wind Offshore": "OffshoreWind", "Battery": "Battery"}
onY = defaultdict(lambda: {"England": 0, "Scotland": 0, "Wales": 0, "NI": 0})
appsY = defaultdict(lambda: {"Solar": 0, "OnshoreWind": 0, "Battery": 0, "OffshoreWind": 0})
for r in allrows:
    s = pdate(r[SUB])
    if not s or s.year < 2008: continue
    if tech(r) == "Wind Onshore":
        onY[s.year]["NI" if ctry(r) == "Northern Ireland" else ctry(r)] += 1
    if tech(r) in BUCKET:
        appsY[s.year][BUCKET[tech(r)]] += 1
onshoreAppsByNation = [{"year": y, **onY[y]} for y in sorted(onY)]
appsByTech = [{"year": y, **appsY[y]} for y in sorted(appsY)]

# ------------------------------------------------------------------ route (local vs national)
def route(rows):
    nat = sum(national(r) for r in rows)
    return {"local": len(rows) - nat, "national": nat,
            "nationalPct": round(100 * nat / len(rows), 1) if rows else 0}
routeByTech = sorted(({"tech": t, **route(rs)} for t, rs in byTech.items() if len(rs) >= MIN_N_ROUTE),
                     key=lambda d: -d["nationalPct"])
routeByNation = [{"country": c, **route(byCtry[c])} for c in ORDER_C if c in byCtry]

decommissioned = [{"ref": (r["Ref ID"] or "").strip(), "site": (r["Site Name"] or "").strip(),
                   "operator": (r["Operator (or Applicant)"] or "").strip(), "tech": tech(r),
                   "capMW": (r[CAPC] or "").strip(), "country": ctry(r),
                   "authority": (r[AUTHC] or "").strip()} for r in scope if decom(r)]

phase1 = {"overall": overall, "funnelTech": funnelTech, "funnelCountry": funnelCountry,
          "durations": durations, "pendingAging": pendingAging,
          "approvalOverallByYear": approvalOverallByYear, "approvalOnshoreByYear": approvalOnshoreByYear,
          "onshoreAppsByNation": onshoreAppsByNation, "appsByTech": appsByTech,
          "routeByTech": routeByTech, "routeByNation": routeByNation, "decommissioned": decommissioned}

# ================================================================== PHASE1B
# Application -> FIRST decision. A record refused and later granted (or the reverse) is
# classed by whichever decision came first.
def r1(x): return int(x * 10 + 0.5) / 10          # round half up to 1 dp
def first_decision(r):
    s, g, rf = pdate(r[SUB]), pdate(r[GCOL]), pdate(r[RCOL])
    if not s or not (g or rf): return None
    if g and (not rf or g <= rf): kind, d = "g", g
    else: kind, d = "r", rf
    m = months(s, d)
    return (kind, m) if m >= 0 else None
decTbl = []
for t, rs in byTech.items():
    fd = [x for x in map(first_decision, rs) if x]
    gs = [m for k, m in fd if k == "g"]; rfs = [m for k, m in fd if k == "r"]
    if len(gs) < MIN_N_DECISION: continue
    decTbl.append({"tech": t, "nGrant": len(gs), "medGrant": r1(median(gs)),
                   "nRefuse": len(rfs), "medRefuse": r1(median(rfs)) if rfs else None})
decTbl.sort(key=lambda d: -d["medGrant"])

is_decided = lambda r: pdate(r[GCOL]) is not None or pdate(r[RCOL]) is not None
undec = [r for r in scope if not is_decided(r)]
decidedUndecided = {"decided": len(scope) - len(undec), "undecided": len(undec),
                    "undecByStatus": dict(Counter(S(r) for r in undec).most_common())}

sol = [(months(pdate(r[SUB]), pdate(r[GCOL])), num(r[CAPC]), r)
       for r in byTech.get("Solar Photovoltaics", []) if pdate(r[SUB]) and pdate(r[GCOL])]
sol = [x for x in sol if x[0] >= 0]
def share(f): return round(100 * sum(1 for m, _, _ in sol if f(m)) / len(sol), 1) if sol else 0
byCap = {}
for lab, lo, hi in [("<1MW", 0, 1), ("1-5MW", 1, 5), ("5-50MW", 5, 50), ("50MW+", 50, 1e9)]:
    xs = [m for m, c, _ in sol if lo <= c < hi]
    byCap[lab] = {"n": len(xs), "med": r1(median(xs)) if xs else None}
solarDiag = {"n": len(sol), "within3": share(lambda m: m <= 3), "within6": share(lambda m: m <= 6),
             "within12": share(lambda m: m <= 12), "pctZeroToOne": share(lambda m: m < 1), "byCap": byCap}

# illustrative records: the median-capacity solar grant in each size band (deterministic)
solarSample = []
for lo, hi in [(0, 1), (1, 5), (5, 25), (25, 50), (50, 200), (200, 1e9)]:
    cand = sorted((x for x in sol if lo <= x[1] < hi), key=lambda x: (x[1], x[2]["Ref ID"]))
    if not cand: continue
    m, c, r = cand[len(cand) // 2]
    solarSample.append({"site": (r["Site Name"] or "").strip()[:40], "auth": (r[AUTHC] or "").strip(),
                        "cap": round(c, 2), "sub": r[SUB].strip(), "grant": r[GCOL].strip(), "m": round(m, 1)})

phase1b = {"decTbl": decTbl, "decidedUndecided": decidedUndecided, "pendingBands": pendingBands,
           "solarDiag": solarDiag, "solarSample": solarSample}

(PROC / "phase1_data.json").write_text(json.dumps(phase1, indent=2), encoding="utf-8")
(PROC / "phase1b_data.json").write_text(json.dumps(phase1b, indent=2), encoding="utf-8")
print(f"[{'distinct projects' if DEDUP else 'every row'}; pending bands as of {REF}] "
      f"{R.RAW.name} -> phase1_data.json, phase1b_data.json")
print("  overall:", {k: overall[k] for k in ("n", "granted", "refused", "approvalRatePct", "pending", "op", "national")})
