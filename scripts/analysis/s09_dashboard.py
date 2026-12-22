"""Step 9: standalone HTML dashboard (outputs/dashboard/iehp_dashboard.html).

Reads committed pipeline outputs plus the challenge's Financial Impacts spreadsheet (cached cell values, default inputs),
embeds them as JSON in scripts/analysis/dashboard_template.html, and writes one self-contained page. Open it in a browser;
d3 7.9.0 is embedded from scripts/analysis/vendor/ (SHA-256 checked), so it works offline.
Sensitive-population rule: only county totals and all-eligible ZCTA measures are embedded; nothing estimates UIS location.
[COMPUTED: scripts/analysis/s09_dashboard.py]
"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import geopandas as gpd
import numpy as np
import openpyxl
import pandas as pd
from config import ROOT, TAB, PROC

XLSX = ROOT / "provided docs" / "CEO Business Challenge - Student Guide Financial Impacts Modeling updated Nov 1.xlsx"
TEMPLATE = Path(__file__).resolve().parent / "dashboard_template.html"
D3 = Path(__file__).resolve().parent / "vendor" / "d3-7.9.0.min.js"   # https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js
D3_SHA256 = "f2094bbf6141b359722c4fe454eb6c4b0f0e42cc10cc7af921fc158fceb86539"
OUT = ROOT / "outputs" / "dashboard" / "iehp_dashboard.html"
if not XLSX.exists():
    sys.exit(f"Missing finance spreadsheet: {XLSX}. Put the challenge file in 'provided docs/' and rerun.")
DATA = {}


def dump(name, df):
    df = df.replace({np.nan: None})
    DATA[name] = json.loads(df.to_json(orient="records", double_precision=6))


SID = {"Guide low ~8% (110,000)": ("guide_low", "Guide low 110,000"), "Guide mid ~9% (IEHP 119,600)": ("guide_mid", "Guide middle 119,600"),
       "Guide high ~10% (130,000)": ("guide_high", "Guide high 130,000")}


def sid(s):
    if s in SID:
        return SID[s][0]
    return "board_" + s.split(" (")[0].lower()


def short(s):
    if s in SID:
        return SID[s][1]
    return "Board " + s.split(" (")[0].lower()


# 1. scenarios: one row per scenario
sc = pd.read_csv(TAB / "s04_scenarios_movers.csv")
sc["set"] = np.where(sc.set.str.startswith("guide"), "Student guide (Nov 1)", "IEHP board (Aug 10)")
gr = pd.read_csv(TAB / "s04_ffs_growth_iehp_only.csv")
pub = gr[gr.existing_ffs_base.str.startswith("as published")].set_index("scenario")
lag = gr[gr.existing_ffs_base.str.startswith("lag")].set_index("scenario")
ap = pd.read_csv(TAB / "s04_all_plan_mover_scenarios.csv")
ep = pd.read_csv(TAB / "s04_extra_patients_per_ffs_provider.csv")
epb = ep[(ep.group == "pcp") & (ep.definition == "b")]
rows = []
for _, r in sc.iterrows():
    a = ap[ap.scenario == r.scenario].set_index("non_iehp_rate_multiple_of_iehp")
    e0 = epb[(epb.scenario == r.scenario) & (epb.dormancy == 0)].iloc[0]
    e34 = epb[(epb.scenario == r.scenario) & (np.isclose(epb.dormancy, 0.344))].iloc[0]
    rows.append(dict(scenario_id=sid(r.scenario), set=r.set, scenario=short(r.scenario).strip() + f" {int(r.movers):,}" * (not r.scenario in SID), movers=int(r.movers),
                     share_of_iehp_medical=r.share_of_1321983_factsheet_medical,
                     riverside=round(r.riverside_if_split_by_iehp_members), san_bernardino=round(r.san_bernardino_if_split_by_iehp_members),
                     existing_ffs=int(pub.loc[r.scenario, "existing_ffs"]),
                     ffs_multiple=pub.loc[r.scenario, "ffs_population_multiple"], ffs_multiple_lag_adj=lag.loc[r.scenario, "ffs_population_multiple"],
                     other_plans_half=round(a.loc[0.5, "non_iehp_movers"]), other_plans_same=round(a.loc[1.0, "non_iehp_movers"]),
                     other_plans_double=round(a.loc[2.0, "non_iehp_movers"]),
                     extra_per_accepting_pc_65=e0.extra_per_accepting_provider_lo, extra_per_accepting_pc_40=e0.extra_per_accepting_provider_hi,
                     extra_per_accepting_pc_65_dormant=e34.extra_per_accepting_provider_lo, extra_per_accepting_pc_40_dormant=e34.extra_per_accepting_provider_hi))
dump("scenarios", pd.DataFrame(rows))

# 2. extra patients per accepting PC record, definitions a/b/e, dormancy 0 and 34.4%
q = ep[(ep.group == "pcp") & ep.definition.isin(["a", "b", "e"]) & (np.isclose(ep.dormancy, 0) | np.isclose(ep.dormancy, 0.344))].copy()
q["set"] = np.where(q.set == "guide_primary", "Student guide (Nov 1)", "IEHP board (Aug 10)")
q["scenario_id"] = q.scenario.map(sid)
q["dormancy"] = q.dormancy.round(3)
q["key"] = q.scenario_id + "|" + q.definition + "|" + q.dormancy.astype(str)
dump("extra_patients", q[["key", "set", "scenario_id", "movers", "definition", "definition_label", "providers", "dormancy",
                          "extra_per_accepting_provider_lo", "extra_per_accepting_provider_hi", "extra_per_provider_all_accept"]])

# 3-4. finance: cached values of the challenge's Financial Impacts spreadsheet (updated Nov 1)
wb = openpyxl.load_workbook(XLSX, data_only=True)
ws = wb["Segment & Cost Scenarios"]
fin = []
for case, col in [("Low", "B"), ("Middle", "C"), ("High", "D")]:
    v = lambda r: float(ws[f"{col}{r}"].value)
    fin.append(dict(case=case, movers=int(v(63)), revenue_lost=v(66), medical_no_longer_paid=v(67), variable_ops_saved=v(68),
                    net_effect=v(69), stranded_fixed_cost=v(70), margin_given_up=v(71), revenue_pmpm=v(72),
                    state_net_year1=v(77), state_net_year2=v(79)))
dump("finance_scenarios", pd.DataFrame(fin))
mix = []
for case, col in [("Healthier", "B"), ("Base", "C"), ("Sicker", "D")]:
    v = lambda r: float(ws[f"{col}{r}"].value)
    mix.append(dict(mix=case, chronic_share=v(84), cost_factor=v(86), revenue_lost=v(87), medical_no_longer_paid=v(88),
                    net_effect_iehp=v(90), net_effect_state_year1=v(91)))
dump("finance_mix", pd.DataFrame(mix))
segs = [dict(segment=ws[f"A{r}"].value, share=float(ws[f"B{r}"].value), monthly_payment=float(ws[f"C{r}"].value)) for r in range(43, 48)]
dump("finance_segments", pd.DataFrame(segs))

# 5. ZCTA table + simplified polygons (all 169 IE-touching ZCTAs; 130 ranked)
am = pd.read_csv(TAB / "s03_access_measures_by_zcta.csv", dtype={"zcta": str})
gk = pd.read_csv(TAB / "s06_gap_ranking_zcta.csv", dtype={"zcta": str})
z = am[["zcta", "county", "elig_2026_09", "is_suppressed", "min_base_ok", "eb_per1000_pcp__b", "fca_gvar_pcp__b", "fca_gvar_specialist_all__b", "fca_gvar_mh__b", "ruca"]]
z = z.merge(gk[["zcta", "rank_equal", "rank_sweep_p5", "rank_sweep_p95", "top_decile_freq_combined_min", "raw_ratio_rank_EB_pcp",
                "exposure_weighted_rank_equal", "tier", "shortfall_pct_PCP", "shortfall_pct_MH", "shortfall_pct_SPEC", "shortfall_pct_DENTAL", "shortfall_pct_NEED"]],
            on="zcta", how="left")
g = gpd.read_file(PROC / "zcta_geometry_region.gpkg")
g["zcta"] = g.zcta.astype(str).str.zfill(5)
g = g[g.zcta.isin(z.zcta)].to_crs(3310)
g["geometry"] = g.geometry.simplify(400)   # metres, CA Albers
g = g.to_crs(4326)
g["geom"] = g.geometry.apply(lambda s: json.dumps(s.__geo_interface__, separators=(",", ":")))
g["geom"] = g.geom.str.replace(r"(\d+\.\d{4})\d+", r"\1", regex=True)
z = z.merge(g[["zcta", "geom"]], on="zcta", how="left")
z["tier"] = z.tier.str.extract(r"Tier (\d)")[0].astype(float).fillna(0).astype(int)
dump("zcta", z)

# 6. IE vs neighbouring counties, 30 km catchment, definition b
nb = pd.read_csv(TAB / "s05_ie_vs_neighbour_catchment_by_category.csv")
dump("neighbours", nb[nb.spec == "g30"][["group", "ie_to_neighbour_ratio", "ie_to_la_oc_sd_ratio", "ie_eligible_weighted_mean", "neighbour_counties_mean"]])

# 7. supply definitions (primary care MD+NP, MH, specialists, dental)
sd = pd.read_csv(TAB / "s02_supply_counts_by_definition.csv")
sd["key"] = sd.group + "|" + sd.definition
dump("supply_definitions", sd[["key", "group", "definition", "label", "records_or_npizip", "riverside", "san_bernardino", "unique_npi"]])

# 8. CHCF all-payer sanity check
ch = pd.read_csv(TAB / "s02_sanity_check_vs_chcf_all_payer.csv")
dump("chcf_check", ch[["measure", "E_IE_per_100k", "CHCF_IE_all_payer_per_100k", "ratio_E_to_CHCF_IE", "E_CA_per_100k", "CHCF_CA_per_100k"]])

# 9. Lorenz: primary-care records (b) vs eligibles across IE-assigned ZCTAs
s = pd.read_parquet(PROC / "supply_by_zcta.parquet")[["zcta", "w_pcp__b"]]
s["zcta"] = s.zcta.astype(str)
lz = am[am.county.isin(["Riverside", "San Bernardino"])][["zcta", "elig_2026_09"]].merge(s, on="zcta", how="left").fillna({"w_pcp__b": 0})
lz = lz[lz.elig_2026_09.notna()]
pts = []
for name, col in [("Medi-Cal eligibles", "elig_2026_09"), ("Primary-care records (b)", "w_pcp__b")]:
    v = np.sort(lz[col].to_numpy(float))
    cz = np.concatenate([[0], np.cumsum(v) / v.sum()])
    cx = np.linspace(0, 1, len(cz))
    gini = 1 - 2 * np.trapezoid(cz, cx)
    pts += [dict(series=name, zcta_share=float(x), cumulative_share=float(y), gini=float(gini)) for x, y in zip(cx, cz)]
dump("lorenz", pd.DataFrame(pts))

# 10. Medicaid_Patients flag by provider type (types with >=200 rows)
fl = pd.read_csv(TAB / "s04_medicaid_flag_coverage_by_type.csv", dtype={"ptype": str})
dump("medicaid_flag", fl[fl.rows >= 200].sort_values("rows", ascending=False)[["ptype", "ptype_desc", "rows", "flagged", "flagged_share"]])

# 11. correlations (requested + extra), BH adjusted
co = pd.read_csv(TAB / "s05_correlation_tests.csv")
dump("correlations", co[["id", "family", "question", "n", "estimate", "ci_lo", "ci_hi", "p_adj_BH", "significant_adj_0.05"]].rename(columns={"significant_adj_0.05": "significant"}))

# 12. stability: demand perturbation (ZCTA level)
st = pd.read_csv(TAB / "s06_demand_perturbation_stability.csv")
dump("stability_demand", st[["alpha", "realised_cv_of_zcta_transition_share", "mean_spearman_vs_baseline_equal_ZCTA", "p5_spearman_equal_ZCTA", "top_quartile_retention_ZCTA"]])

# 13. existing FFS series, two counties, from 2024
fs = pd.read_csv(TAB / "s04_existing_ffs_series_two_counties.csv")
dump("ffs_series", fs[fs.month >= "2024-01"])

# ---- write the page
payload = json.dumps(DATA, separators=(",", ":")).replace("</", "<\\/")
html = TEMPLATE.read_text()
assert html.count("__DASH_DATA__") == 1 and html.count("__D3__") == 1
import hashlib
d3_src = D3.read_bytes()
if hashlib.sha256(d3_src).hexdigest() != D3_SHA256:
    sys.exit(f"{D3} does not match the pinned SHA-256; re-download d3 7.9.0 from jsDelivr.")
html = html.replace("__D3__", d3_src.decode())
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(html.replace("__DASH_DATA__", payload))
print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB, {len(DATA)} datasets)")
