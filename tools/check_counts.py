#!/usr/bin/env python3
"""Check that results/counts.json agrees with the CSVs and Lean files it summarises.

  python3 -I tools/check_counts.py

Recounts from results/{dangling-refs,all-tagged-refs,theorems,textual-faults}.csv.gz,
results/dangling-refs.md and NlLaw/{D,C}/*.lean, and exits 1 on any mismatch. Needs no
cache and no Lean, so CI runs it on every push.
"""
import collections, csv, glob, gzip, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
bad = []


def check(name, got, want):
    if got != want:
        bad.append(f"{name}: recounted {got}, counts.json says {want}")


def rows(name):
    with gzip.open(os.path.join(RES, name), "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


c = json.load(open(os.path.join(RES, "counts.json")))

# every tagged reference, by class / context / status
allr = rows("all-tagged-refs.csv.gz")
A = collections.Counter((r["class"], r["ctx"], r["status"]) for r in allr)
n = lambda cls, ctx=None, st=None: sum(v for (a, b, s), v in A.items()
                                      if a == cls and (ctx is None or b == ctx) and (st is None or s == st))
check("tagged_references_total", len(allr), c["tagged_references_total"])
check("checked_by_kernel.internal", n("internal") - n("internal", st="whole-regelingen"), c["checked_by_kernel"]["internal"])
check("checked_by_kernel.external", n("external"), c["checked_by_kernel"]["external"])
lt = c["results_law_text"]
check("internal_dangling", n("internal", "law", "dangling"), lt["internal_dangling"])
check("external_dangling_node", n("external", "law", "dangling"), lt["external_dangling_node"])
check("external_target_not_in_force", n("external", "law", "dangling-regelingen"), lt["external_target_not_in_force"])
check("internal_to_repealed_placeholder", n("internal", "law", "repealed-target"), lt["internal_to_repealed_placeholder"])
check("external_to_repealed_placeholder", n("external", "law", "repealed-target"), lt["external_to_repealed_placeholder"])
check("dangling_refs_total_law_text", lt["internal_dangling"] + lt["external_dangling_node"], c["dangling_refs_total_law_text"])
for ctx, key in (("preamble", "results_preamble"), ("quoted", "results_quoted_amending_text"), ("note", "results_editorial_notes")):
    check(f"{key}.references", n("internal", ctx) + n("external", ctx), c[key]["references"])
    check(f"{key}.internal_dangling", n("internal", ctx, "dangling"), c[key]["internal_dangling"])
    check(f"{key}.external_dangling_node", n("external", ctx, "dangling"), c[key]["external_dangling_node"])
    check(f"{key}.external_target_not_in_force", n("external", ctx, "dangling-regelingen"), c[key]["external_target_not_in_force"])
nt = c["not_checkable_tags"]
check("untargeted_empty_doc", n("untargeted-empty"), nt["untargeted_empty_doc"])
check("untargeted_doc_onbekend", n("untargeted-onbekend"), nt["untargeted_doc_onbekend"])
check("eu_celex", n("eu-celex"), nt["eu_celex"])
check("eu_celex_malformed", n("eu-celex", st="form-bad"), nt["eu_celex_malformed"])
check("other_links", n("other-link"), nt["other_links"])

# the dangling report is exactly the failing rows of the full list
dang = rows("dangling-refs.csv.gz")
check("dangling-refs.csv.gz rows", len(dang),
      sum(v for (a, b, s), v in A.items() if s in ("dangling", "dangling-regelingen", "form-bad")))

# theorems: one row per theorem; the fault lists the kernel proved add up to the same numbers
th = rows("theorems.csv.gz")
check("lean.theorems", len(th), c["lean"]["theorems"])
F = collections.Counter()
for r in th:
    F[(r["class"], r["context"])] += int(r["faults"])
check("theorems: internal-dangling law", F[("internal-dangling", "law")], lt["internal_dangling"])
check("theorems: external-dangling law", F[("external-dangling", "law")], lt["external_dangling_node"])
check("theorems: external-regelingen-not-in-force law", F[("external-regelingen-not-in-force", "law")], lt["external_target_not_in_force"])
check("theorems: internal-repealed-target law", F[("internal-repealed-target", "law")], lt["internal_to_repealed_placeholder"])
check("theorems: external-repealed-target law", F[("external-repealed-target", "law")], lt["external_to_repealed_placeholder"])

# Lean sources: module and theorem counts
check("lean.data_modules", len(glob.glob(os.path.join(ROOT, "NlLaw", "D", "*.lean"))), c["lean"]["data_modules"])
cfiles = glob.glob(os.path.join(ROOT, "NlLaw", "C", "*.lean"))
check("lean.check_modules", len(cfiles), c["lean"]["check_modules"])
check("theorems in NlLaw/C", sum(len(re.findall(r"^theorem ", open(p).read(), re.M)) for p in cfiles), c["lean"]["theorems"])

# textual heuristic
tf = rows("textual-faults.csv.gz")
check("textual_citations.faults", len(tf), c["textual_citations"]["faults"])

# the headline of the human-readable report
md = open(os.path.join(RES, "dangling-refs.md")).read()
m = re.search(r"Headline: ([\d,]+) dangling references in the enacted text\*\* \(([\d,]+) internal \+ ([\d,]+) external\)", md)
if not m:
    bad.append("dangling-refs.md: headline not found")
else:
    got = [int(x.replace(",", "")) for x in m.groups()]
    check("dangling-refs.md headline", got, [c["dangling_refs_total_law_text"], lt["internal_dangling"], lt["external_dangling_node"]])

if bad:
    print("counts.json disagrees with the files it summarises:")
    print("\n".join("  " + b for b in bad))
    sys.exit(1)
print(f"ok: counts.json agrees with {len(allr):,} references, {len(th):,} theorems, "
      f"{len(cfiles)} check modules and the dangling report")
