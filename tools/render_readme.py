#!/usr/bin/env python3
"""Fill tools/README.template.md with numbers from results/counts.json -> README.md."""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
c = json.load(open(os.path.join(ROOT, "results", "counts.json")))
# Build measurements (tools/build_stats.py) and the download time implied by 1 request/s.
bp = os.path.join(ROOT, "results", "build.json")
c["build"] = json.load(open(bp)) if os.path.exists(bp) else {"wall_clock": "not measured", "peak_rss_per_process_mb": "?", "lean_num_threads": 2, "machine": "?"}
c["fetch_hours"] = f"{c['regelingen_in_force_sru'] * 1.05 / 3600:.1f}"
c["bwbv"] = c["regelingen_in_force_by_prefix"]["BWBV"]
c["regelingen_not_checked"] = ", ".join(c["regelingen_not_checked"]) or "none"


def fmt(v):
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, dict):
        return ", ".join(f"{k} {fmt(x)}" for k, x in v.items())
    return str(v)


t = c.get("textual_citations", {})
c["textual"] = "\n".join([
    f"- Citations found: {fmt(t.get('found', 0))}. Unresolved (no target determined, not checked): {fmt(t.get('unresolved', 0))}",
    f"- Resolved to a regeling in force: {fmt(t.get('resolved', 0))}; cited artikel exists: {fmt(t.get('ok', 0))}",
    f"- Cited artikel not found: {fmt(t.get('faults', 0))} **unverified candidates** "
    f"(bare {fmt(t.get('faults_bare', 0))}, named {fmt(t.get('faults_named', 0))}), in "
    f"[results/textual-faults.csv.gz](results/textual-faults.csv.gz)",
    f"- Measured precision of those candidates, 40 judged by hand: **{t.get('precision', 'not measured')}** "
    f"([sample with judgements](results/textual-precision-sample.csv)). Most candidates cite another law "
    f"(an EU regulation, a treaty, a law named earlier in the sentence) that a pattern finder cannot tell "
    f"apart from the host. They are not faults, and are not reported as such.",
])


def get(path):
    v = c
    for p in path.split("."):
        v = v[p]
    return fmt(v)


tpl = open(os.path.join(ROOT, "tools", "README.template.md")).read()
out = re.sub(r"\{\{([\w.]+)\}\}", lambda m: get(m.group(1)), tpl)
open(os.path.join(ROOT, "README.md"), "w").write(
    "<!-- Generated from tools/README.template.md by tools/render_readme.py. Edit the template. -->\n" + out)
print("README.md written")
