#!/usr/bin/env python3
"""Generate Lean data, kernel-checked reference theorems and results from cached BWB XML.

  python3 tools/generate.py parse   [--ids ...]          XML -> .cache/parsed/<id>.json.gz
  python3 tools/generate.py emit    [--check-ids ...]    parsed -> NlLaw/{Index,D/*,C/*}.lean, results/
  python3 tools/generate.py all     [--check-ids ...]

`--check-ids` limits which regelingen get check modules (the pilot); every regelingen they
reference that is in the cache still gets a data module, so external references resolve.
Without it every cached regelingen is checked.

Every decision about what counts as a reference, and where it must resolve, is in this
file and documented in README.md ("What counts as a reference").
"""
import argparse, collections, csv, datetime, glob, gzip, json, os, re, sys, urllib.parse, zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache")
DATE = "2026-12-09"

# Elements carrying `bwb-ng-variabel-deel` that are NOT structural nodes. Everything else
# that carries that attribute (boek, titeldeel, hoofdstuk, afdeling, paragraaf, artikel,
# bijlage, divisie, ...) is a node. lid and li are subdivisions of their artikel.
NOT_NODE = {"lid", "li", "lijst", "intitule", "citeertitel", "aanhef", "wetsluiting",
            "considerans", "considerans.al", "intref", "extref", "al", "tabel", "table",
            "nota-toelichting", "toelichting", "afkondiging", "slotformulering",
            "ondertekening", "dagtekening", "plaatsing", "titel", "kop", "regeling-sluiting",
            "structuurtekst", "officiele-inhoudsopgave", "circulaire.aanhef", "tekst"}
# `titel` is a node only when it is a structural element (it then has a `kop`); inside a
# `kop` it is a heading. Handled in node_kind().

# Ancestors that put a reference outside the enacted text of the host:
NOTE_TAGS = {"redactie", "opmerkingen-inhoud", "meta-data", "noot", "aantekeningen",
             "nota-toelichting", "toelichting", "artikel.toelichting", "tekstcorrectie"}
# An artikel whose body starts like this is an amending article of another regelingen
# (KOOP collapses those to "Wijzigt het Burgerlijk Wetboek Boek 3."); its references
# belong to the amended law and go to the amending ("quoted") class.
AMEND_RE = re.compile(r"^\[?\s*(?:Wijzigt|Wijziging(?:en)? (?:van|in)|Dit artikel wijzigt|Deze wijziging|Bevat wijzigingen)\b")
# ... or whose text is an amendment instruction ("In artikel 4.22 ... wordt ... vervangen door").
AMEND_INSTR = re.compile(r"\b(?:wordt|worden)\s+(?:als volgt\s+)?gewijzigd\b|\b(?:wordt|worden)\s+(?:[^.;:]{0,120}?\s)?"
                         r"(?:vervangen door|ingevoegd|toegevoegd|geschrapt|vernummerd|verletterd)\b|\bkomt\s+te\s+luiden\b|"
                         r"\bkomen\s+te\s+luiden\b|\bwordt\s+een\s+(?:artikel|lid|onderdeel)\b")
# References in the aanhef/considerans state the legal basis as it was at enactment.
PREAMBLE_TAGS = {"aanhef", "considerans", "considerans.al", "afkondiging", "circulaire.aanhef"}


def is_quote_tag(tag):
    """Text quoted from, or inserted into, another regelingen (amendment instructions)."""
    return tag.startswith("wijzig") or tag in {"citaat", "nieuwe-tekst", "tekstwijziging",
                                               "wat", "vervang", "voeg-in"}


def norm_nr(s):
    """Designations are compared after: `_` -> space (jci encodes spaces as `_`),
    whitespace collapsed, one trailing period dropped. Applied to both sides alike."""
    s = re.sub(r"\s+", " ", (s or "").replace("_", " ").strip())
    return s[:-1].rstrip() if s.endswith(".") else s


def node_kind(e):
    if not e.get("bwb-ng-variabel-deel"):
        return None
    if e.tag == "titel":
        return "titel" if e.find("kop") is not None else None
    if e.tag in NOT_NODE:
        return None
    return e.tag


def own_jci(e):
    """The node's own jci designation: version 1.3 if present, else 1.0 (same parameters)."""
    md = e.find("meta-data")
    if md is None:
        return None
    found = {}
    for j in md.iter("jci"):
        v = j.get("verwijzing", "")
        ver = j.get("versie") or ("1.3" if v.startswith("jci1.3") else "1.0")
        comps = [kv.partition("=") for kv in v.split("&")[1:]]
        comps = [(k, val) for k, _, val in comps if k not in ("z", "g")]
        if comps and ver not in found:
            found[ver] = (comps[-1][0], norm_nr(urllib.parse.unquote(comps[-1][1])))
    return found.get("1.3") or found.get("1.0")


# Element names that KOOP's links address under another name: the annexes of treaties are
# `verdragtekst` elements, linked as `bijlage=`. Applied to element names only (fallback).
KIND_ALIAS = {"verdragtekst": "bijlage"}


def text_of(e, limit=200):
    s = re.sub(r"\s+", " ", "".join(e.itertext())).strip()
    return s[:limit]


# ---------------------------------------------------------------- jci parsing

def parse_jci(doc):
    """'jci1.3:c:BWBR0001840&hoofdstuk=7&artikel=132a&z=..&g=..' ->
       (bwb, [(key, value), ...] without z/g, g-date)"""
    m = re.match(r"jci1\.\d+:([a-z]):(BW[A-Z]{2}\d+)(.*)$", doc)
    if not m:
        return None
    comps, g = [], ""
    for kv in m.group(3).split("&"):
        if not kv:
            continue
        k, _, v = kv.partition("=")
        v = urllib.parse.unquote(v)
        if k == "g":
            g = v
        elif k == "z":
            pass
        else:
            comps.append((k, norm_nr(v)))
    return m.group(2), comps, g, m.group(1)


SUBLEVEL = {"lid", "onderdeel", "sub", "subonderdeel", "aanhef", "zin", "punt"}


def jci_target(comps):
    """Target node of a jci link: the artikel if named (containers ignored, see README),
    else the deepest structural component, inside the components named before it.
    Components below the artikel (lid, onderdeel) are returned separately, unchecked."""
    struct = [(k, v) for k, v in comps if k not in SUBLEVEL]
    below = [(k, v) for k, v in comps if k in SUBLEVEL]
    if not struct:
        return "", "", [], below
    for i, (k, v) in enumerate(struct):
        if k == "artikel":
            return "artikel", v, list(reversed(struct[:i])), below
    k, v = struct[-1]
    return k, v, list(reversed(struct[:-1])), below


# ---------------------------------------------------------------- parse

def parse_xml(path, rid):
    root = ET.fromstring(gzip.open(path).read())
    wg = root.find("wetgeving")
    if wg is None:
        wg = root
    ct = wg.find("citeertitel")
    meta = {
        "id": rid,
        "soort": wg.get("soort", ""),
        "toestand": root.get("inwerkingtreding", ""),
        "citeertitel": norm_nr((ct.text or "") if ct is not None else ""),
        "intitule": text_of(wg.find("intitule"), 400) if wg.find("intitule") is not None else "",
        "file": os.path.basename(path)[:-3],
    }
    nodes = []          # [kind, nr, parent_index(-1 root), live, subs, status, labelid, quoted]
    refs = []
    counts = collections.Counter()

    def walk(e, parent_node, ctx, quoted, noted, artikel_idx, subpath, preamble=False):
        k = node_kind(e) if not noted else None
        if k and quoted:
            counts["nodes_quoted"] += 1      # structure of another law, quoted: not a host node
            k = None
        me = parent_node
        if k:
            # Identity = the node's own jci 1.3 designation (meta-data/jcis/jci), which is
            # what references link to; heading number (kop/nr) only when there is no jci.
            own = own_jci(e)
            if own:
                k, nr = own
            else:
                kop = e.find("kop")
                nr = norm_nr(kop.findtext("nr")) if kop is not None else ""
                k = KIND_ALIAS.get(k, k)
                counts["nodes_without_own_jci"] += 1
            status = e.get("status", "")
            nodes.append([k, nr, parent_node, status != "vervallen", [], status, e.get("label-id", ""), quoted])
            me = len(nodes) - 1
            if k == "artikel":
                artikel_idx, subpath = me, []
                body = " ".join("".join(x.itertext()) for x in e if x.tag not in ("kop", "meta-data"))
                body = re.sub(r"\s+", " ", body).strip()
                if AMEND_RE.match(body) or AMEND_INSTR.search(body):
                    counts["amending_articles"] += 1
                    nodes[me][7] = True          # marks the artikel as amending (refs only)
        if e.tag in ("lid", "li") and quoted and not noted:
            counts["sub_quoted"] += 1
        elif e.tag in ("lid", "li") and artikel_idx is not None and not noted:
            nr = norm_nr(e.findtext("lidnr") if e.tag == "lid" else e.findtext("li.nr"))
            subpath = subpath + [nr or "?"]
            nodes[artikel_idx][4].append(".".join(subpath))
            counts["sub_" + ("repealed" if not nodes[artikel_idx][3] else "live")] += 1
        if e.tag in ("intref", "extref"):
            amending = artikel_idx is not None and nodes[artikel_idx][7]
            ctx_class = "note" if noted else ("quoted" if quoted or amending else
                                             ("preamble" if preamble else "law"))
            refs.append(make_ref(e, me, ctx_class, ctx))
            return
        for c in e:
            walk(c, me, ctx if ctx else (e.tag if me == -1 and e.tag not in ("toestand", "wetgeving", "wet-besluit", "wettekst", "regeling", "regeling-tekst") else ctx),
                 quoted or is_quote_tag(c.tag), noted or c.tag in NOTE_TAGS, artikel_idx, subpath,
                 preamble or c.tag in PREAMBLE_TAGS)

    def make_ref(e, site_idx, ctx_class, ctx):
        r = {"tag": e.tag, "site": site_idx, "ctx": ctx_class, "where": ctx or "",
             "doc": e.get("doc", ""), "bwb": e.get("bwb-id", ""), "label_id": e.get("label-id", ""),
             "reeks": e.get("reeks", ""), "text": text_of(e, 160)}
        return r

    walk(root, -1, "", False, False, None, [])
    for n in nodes:
        n[4] = " ".join(n[4])
    return {"meta": meta, "nodes": nodes, "refs": refs, "counts": dict(counts)}


def cmd_parse(ids, index):
    out = os.path.join(CACHE, "parsed")
    os.makedirs(out, exist_ok=True)
    regs = {r["id"]: r for r in index["regs"]}
    paths = sorted(glob.glob(os.path.join(CACHE, "xml", "*", "*.xml.gz")))
    n = 0
    for p in paths:
        rid = p.split(os.sep)[-2]
        if ids and rid not in ids:
            continue
        dst = os.path.join(out, rid + ".json.gz")
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(p) and \
                os.path.getmtime(dst) >= os.path.getmtime(__file__):
            continue
        try:
            d = parse_xml(p, rid)
        except ET.ParseError as ex:
            print(f"  {rid}: XML parse error {ex}", file=sys.stderr)
            continue
        d["meta"]["type"] = regs.get(rid, {}).get("type", "")
        d["meta"]["title"] = regs.get(rid, {}).get("title", "")
        with gzip.open(dst + ".tmp", "wt", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(dst + ".tmp", dst)
        n += 1
        if n % 1000 == 0:
            print(f"  parsed {n}", file=sys.stderr, flush=True)
    print(f"parsed {n} regelingen")


# ---------------------------------------------------------------- trees & Lean text

def lean_str(s):
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\t", " ")
    return '"' + "".join(c if c.isprintable() else " " for c in s) + '"'


def heap_codes(n):
    """Balanced tree over 0..n-1 (in-order); returns code per index and root structure."""
    codes = [0] * n

    def rec(lo, hi, code, depth):
        if lo >= hi:
            return
        m = (lo + hi) // 2
        codes[m] = code
        # going left appends bit 0, right appends bit 1, read lowest bit first:
        # code = sentinel(1) at the top, first move at bit 0.
        rec(lo, m, code_child(code, depth, 0), depth + 1)
        rec(m + 1, hi, code_child(code, depth, 1), depth + 1)

    rec(0, n, 1, 0)
    return codes


def code_child(code, depth, bit):
    # code has `depth` path bits below a sentinel bit at position `depth`.
    # child: path bit at position `depth`, sentinel moves to `depth+1`.
    path = code - (1 << depth)
    return path + (bit << depth) + (1 << (depth + 1))


def emit_tree(name, items, render, out, chunk=256):
    """Emit `def name : T _` as a balanced tree; subtrees of <= chunk items become defs."""
    counter = [0]

    def rec(lo, hi):
        if lo >= hi:
            return ".leaf"
        if hi - lo <= chunk and hi - lo < len(items):
            sub = f"{name}_{counter[0]}"
            counter[0] += 1
            out.append(f"def {sub} : T {TYPE[0]} := {inner(lo, hi)}")
            return sub
        m = (lo + hi) // 2
        return f"(.node {rec(lo, m)} {render(items[m])} {rec(m + 1, hi)})"

    def inner(lo, hi):
        if lo >= hi:
            return ".leaf"
        m = (lo + hi) // 2
        return f"(.node {inner(lo, m)} {render(items[m])} {inner(m + 1, hi)})"

    body = rec(0, len(items)) if len(items) > chunk else inner(0, len(items))
    out.append(f"def {name} : T {TYPE[0]} := {body}")


TYPE = ["Node"]


def lid(rid):
    return "r_" + rid


# ---------------------------------------------------------------- resolution

class Resolver:
    def __init__(self, parsed):
        self.p = parsed
        self.codes = {rid: heap_codes(len(d["nodes"])) for rid, d in parsed.items()}
        self.by_kn = {}
        for rid, d in parsed.items():
            m = collections.defaultdict(list)
            for i, n in enumerate(d["nodes"]):
                m[(n[0], n[1])].append(i)
            self.by_kn[rid] = m

    def ancestors(self, rid, i):
        nodes = self.p[rid]["nodes"]
        out = []
        j = nodes[i][2]
        while j != -1:
            out.append((nodes[j][0], nodes[j][1]))
            j = nodes[j][2]
        return out

    @staticmethod
    def subseq(w, anc):
        it = iter(anc)
        return all(any(a == x for a in it) for x in w)

    def resolve(self, rid, kind, nr, w):
        """-> (node_index or None, w_used, note). Mirrors NlLaw.hits."""
        cands = self.by_kn[rid].get((kind, nr), [])
        if not cands:
            near = [n for (k, n) in self.by_kn[rid] if k == kind and n.lower() == nr.lower()]
            note = f"differs only in letter case from existing {kind} {near[0]}" if near else "no such node"
            return None, w if kind != "artikel" else [], note
        if kind == "artikel":
            if len(cands) == 1:
                ok = self.subseq(w, self.ancestors(rid, cands[0]))
                return cands[0], [], ("" if ok else "container mismatch (ignored for artikel)")
            good = [c for c in cands if self.subseq(w, self.ancestors(rid, c))]
            if good:
                return good[0], w, ("ambiguous artikel number, containers used" if len(good) == 1 else "ambiguous artikel number")
            return None, w, "ambiguous artikel number, containers match none"
        good = [c for c in cands if self.subseq(w, self.ancestors(rid, c))]
        if good:
            return good[0], w, ("" if len(good) == 1 else "ambiguous")
        return None, w, "node exists, containers do not match"


CELEX_RE = re.compile(r"^[0-9CE](19[5-9]\d|20[0-2]\d)[A-Z]{1,2}\d{4}(\(\d+\))?$")


def load_bwbidlist():
    path = os.path.join(CACHE, "bwbidlist", "BWBIdList.xml.zip")
    z = zipfile.ZipFile(path)
    info = {}
    ns = "{http://schemas.overheid.nl/bwbidservice}"
    for ev, el in ET.iterparse(z.open(z.namelist()[0])):
        if el.tag == ns + "RegelingInfo":
            rid = el.findtext(ns + "BWBId")
            info[rid] = {
                "verval": el.findtext(ns + "VervalDatum") or "",
                "titel": el.findtext(ns + "OfficieleTitel") or "",
                "citeertitels": [c.findtext(ns + "titel") for c in el.iter(ns + "Citeertitel")],
                "afkortingen": [a.text for a in el.iter(ns + "Afkorting") if a.text] if el.find(ns + "AfkortingLijst") is not None else [],
                "soort": el.findtext(ns + "RegelingSoort") or "",
            }
            el.clear()
    return info


def site_label(d, i, where):
    if i == -1:
        return where or "regeling"
    n = d["nodes"][i]
    return f"{n[0]} {n[1]}".strip()


def wetten_link(rid, node=None):
    base = f"https://wetten.overheid.nl/jci1.3:c:{rid}"
    if node and node[0] == "artikel" and node[1]:
        return base + "&artikel=" + urllib.parse.quote(node[1])
    return base + f"&g={DATE}"


# ---------------------------------------------------------------- emit

def cmd_emit(check_ids, index, ref_chunk=400, data_budget=5000, check_budget=4000):
    in_force = sorted(r["id"] for r in index["regs"])
    types = {r["id"]: r["type"] for r in index["regs"]}
    parsed = {}
    for p in sorted(glob.glob(os.path.join(CACHE, "parsed", "*.json.gz"))):
        rid = os.path.basename(p)[:-8]
        if rid in types:
            with gzip.open(p, "rt", encoding="utf-8") as f:
                parsed[rid] = json.load(f)
    checked = sorted(check_ids) if check_ids else sorted(parsed)
    checked = [c for c in checked if c in parsed]
    bwbinfo = load_bwbidlist()
    R = Resolver(parsed)
    icodes = dict(zip(in_force, heap_codes(len(in_force))))

    # ---- classify and resolve every tagged reference of the checked regelingen
    rows = []                       # one per tagged reference (results/refs-*.csv)
    per = {}                        # rid -> {"int": {ctx:[...]}, "ext": {ctx:[...]}}
    needed = set(checked)
    for rid in checked:
        d = parsed[rid]
        P = {"int": collections.defaultdict(list), "ext": collections.defaultdict(list)}
        for r in d["refs"]:
            site = site_label(d, r["site"], r["where"])
            row = {"host": rid, "site": site, "ctx": r["ctx"], "tag": r["tag"], "text": r["text"],
                   "doc": r["doc"], "class": "", "status": "", "reason": "", "target": "",
                   "link": wetten_link(rid, d["nodes"][r["site"]] if r["site"] >= 0 else None)}
            doc = r["doc"]
            j = parse_jci(doc) if doc.startswith("jci") else None
            if r["reeks"].lower() == "celex" or (r["tag"] == "extref" and re.match(r"^[0-9CE]\d{4}[A-Z]", doc)):
                row["class"] = "eu-celex"
                row["target"] = doc
                row["status"] = "form-ok" if CELEX_RE.match(doc) else "form-bad"
                if row["status"] == "form-bad":
                    row["reason"] = "CELEX number malformed (sector, year 1951-2029, type letter, 4-digit number)"
            elif doc == "":
                row["class"] = "untargeted-empty"
            elif doc == "onbekend":
                row["class"] = "untargeted-onbekend"
                row["target"] = r["bwb"]
            elif j is None:
                row["class"] = "other-link"
                row["target"] = doc
            else:
                bwb, comps, g, ctype = j
                kind, nr, w, below = jci_target(comps)
                row["target"] = bwb + (f" {kind} {nr}" if kind else "") + ("".join(f" {k} {v}" for k, v in below))
                row["jci_g"] = g
                if bwb == rid:
                    row["class"] = "internal"
                    if not kind:
                        row["status"] = "whole-regelingen"
                        rows.append(row)
                        continue
                    idx, wu, note = R.resolve(rid, kind, nr, w)
                    pos = R.codes[rid][idx] if idx is not None else 0
                    P["int"][r["ctx"]].append((site, kind, nr, wu, pos))
                    if idx is None:
                        row["status"], row["reason"] = "dangling", f"no {kind} {nr} in this regeling" + (f" ({note})" if note != "no such node" else "")
                    else:
                        row["status"] = "ok" if d["nodes"][idx][3] else "repealed-target"
                        row["reason"] = note
                else:
                    row["class"] = "external"
                    tgt_ok = bwb in icodes and bwb in parsed
                    if bwb in parsed:
                        needed.add(bwb)
                    ipos = icodes.get(bwb, 0)
                    if not tgt_ok:
                        pos, wu = 0, w
                        info = bwbinfo.get(bwb)
                        row["status"] = "dangling-regelingen"
                        if bwb in icodes:
                            row["status"] = "not-in-build"     # in force, but not fetched/parsed
                            row["reason"] = "target in force but not in this build"
                        elif info is None:
                            row["reason"] = "BWB id unknown to BWBIdList"
                        elif info["verval"] and info["verval"] <= DATE:
                            row["reason"] = f"target regeling expired on {info['verval']}"
                        else:
                            row["reason"] = "BWB id known, but no toestand in force on " + DATE
                    elif kind:
                        idx, wu, note = R.resolve(bwb, kind, nr, w)
                        pos = R.codes[bwb][idx] if idx is not None else 0
                        if idx is None:
                            row["status"], row["reason"] = "dangling", f"target has no {kind} {nr}" + (f" ({note})" if note != "no such node" else "")
                        else:
                            row["status"] = "ok" if parsed[bwb]["nodes"][idx][3] else "repealed-target"
                            row["reason"] = note
                    else:
                        pos, wu = 0, []
                        row["status"] = "ok"
                    P["ext"][r["ctx"]].append((site, bwb, ipos, bwb if tgt_ok else None, kind, nr, wu, pos))
            rows.append(row)
        per[rid] = P

    # ---- Lean output
    for sub in ("D", "C"):
        dd = os.path.join(ROOT, "NlLaw", sub)
        os.makedirs(dd, exist_ok=True)
        for f in glob.glob(os.path.join(dd, "*.lean")):
            os.remove(f)
    hdr = "set_option maxRecDepth 100000\nset_option maxHeartbeats 0\n"

    # Index
    out = [f"-- Generated by tools/generate.py. Do not edit.\n-- BWB ids in force on {DATE} (SRU), {len(in_force)} entries.",
           "import NlLaw.Basic", hdr, "namespace NlLaw", "noncomputable section"]
    TYPE[0] = "String"
    emit_tree("index", in_force, lean_str, out, chunk=512)
    out += ["end", "end NlLaw", ""]
    open(os.path.join(ROOT, "NlLaw", "Index.lean"), "w").write("\n".join(out))

    # Data shards (sorted id order, by node weight)
    data_ids = sorted(needed)
    shard_of, shards, cur, w = {}, [], [], 0
    for rid in data_ids:
        n = len(parsed[rid]["nodes"]) + 20
        if cur and w + n > data_budget:
            shards.append(cur); cur, w = [], 0
        cur.append(rid); w += n
    if cur:
        shards.append(cur)
    TYPE[0] = "Node"
    for k, ids in enumerate(shards):
        mod = f"D{k:05d}"
        out = [f"-- Generated by tools/generate.py. Do not edit.", "import NlLaw.Basic", hdr,
               "namespace NlLaw.D", "open NlLaw", "noncomputable section"]
        for rid in ids:
            shard_of[rid] = mod
            d = parsed[rid]
            m = d["meta"]
            codes = R.codes[rid]
            nodes = d["nodes"]

            def rn(n, codes=codes):
                par = codes[n[2]] if n[2] >= 0 else 0
                return f"⟨{lean_str(n[0])}, {lean_str(n[1])}, nat_lit {par}, {'true' if n[3] else 'false'}, {lean_str(n[4])}⟩"
            emit_tree(f"{lid(rid)}_t", nodes, rn, out)
            # titles can contain "/-" or "-/" (e.g. "IAEA/-"), which would open or close a Lean comment
            doc = (m['citeertitel'] or m['title']).replace("/-", "/ -").replace("-/", "- /")
            out.append(f"/-- {doc} -/")
            out.append(f"def {lid(rid)} : Reg := ⟨{lean_str(rid)}, {lean_str(m['type'] or m['soort'])}, "
                       f"{lean_str(m['citeertitel'] or m['title'])}, {lean_str(m['toestand'])}, {lid(rid)}_t⟩")
        out += ["end", "end NlLaw.D", ""]
        open(os.path.join(ROOT, "NlLaw", "D", mod + ".lean"), "w").write("\n".join(out))

    # Check shards
    def w_lean(w):
        return "[" + ", ".join(f"({lean_str(k)}, {lean_str(v)})" for k, v in w) + "]"

    def iref(q):
        site, kind, nr, w, pos = q
        return f"⟨{lean_str(site)}, {lean_str(kind)}, {lean_str(nr)}, {w_lean(w)}, nat_lit {pos}⟩"

    def eref(q):
        site, bwb, ipos, tgt, kind, nr, w, pos = q
        t = f"D.{lid(tgt)}" if tgt else "Reg.absent"
        return f"⟨{lean_str(site)}, {lean_str(bwb)}, nat_lit {ipos}, {t}, {lean_str(kind)}, {lean_str(nr)}, {w_lean(w)}, nat_lit {pos}⟩"

    def tup(xs):
        return "[" + ", ".join("(" + ", ".join(lean_str(x) for x in t) + ")" for t in xs) + "]"

    theorems = []                   # (module, theorem name, class, ctx, n faults)
    cshards, cur, w = [], [], 0
    blocks = []                     # (rid, kind, ctx, chunk_no, refs)
    for rid in checked:
        for kind in ("int", "ext"):
            for ctx in ("law", "preamble", "quoted", "note"):
                L = per[rid][kind].get(ctx, [])
                for c in range(0, len(L), ref_chunk):
                    blocks.append((rid, kind, ctx, c // ref_chunk, L[c:c + ref_chunk]))
    for b in blocks:
        n = len(b[4]) + 30
        if cur and w + n > check_budget:
            cshards.append(cur); cur, w = [], 0
        cur.append(b); w += n
    if cur:
        cshards.append(cur)
    for k, bl in enumerate(cshards):
        mod = f"C{k:05d}"
        imps = {"NlLaw.Basic", "NlLaw.Index"}
        out = []
        for rid, kind, ctx, cn, L in bl:
            imps.add("NlLaw.D." + shard_of[rid])
            base = f"{lid(rid)}_{kind}_{ctx}_{cn}"
            if kind == "int":
                out.append(f"def {base} : List IRef := [{', '.join(iref(q) for q in L)}]")
                f1 = [(q[0], q[1], q[2]) for q in L if q[4] == 0]
                f2 = [(q[0], q[1], q[2]) for q in L if q[4] != 0 and not node_live(parsed, R, rid, q[4])]
                out.append(f"theorem {base}_faults : intFaults D.{lid(rid)} {base} = {tup(f1)} := by decide +kernel")
                out.append(f"theorem {base}_repealed : intRepealed D.{lid(rid)} {base} = {tup(f2)} := by decide +kernel")
                theorems += [(mod, base + "_faults", "internal-dangling", ctx, len(f1)), (mod, base + "_repealed", "internal-repealed-target", ctx, len(f2))]
            else:
                for q in L:
                    if q[3]:
                        imps.add("NlLaw.D." + shard_of[q[3]])
                out.append(f"def {base} : List ERef := [{', '.join(eref(q) for q in L)}]")
                f1 = [(q[0], q[1]) for q in L if q[3] is None]
                f2 = [(q[0], q[1], q[4], q[5]) for q in L if q[3] and q[4] and q[7] == 0]
                f3 = [(q[0], q[1], q[4], q[5]) for q in L if q[3] and q[4] and q[7] != 0 and not node_live(parsed, R, q[3], q[7])]
                out.append(f"theorem {base}_regs : extRegFaults index {base} = {tup(f1)} := by decide +kernel")
                out.append(f"theorem {base}_nodes : extNodeFaults index {base} = {tup(f2)} := by decide +kernel")
                out.append(f"theorem {base}_repealed : extRepealed index {base} = {tup(f3)} := by decide +kernel")
                theorems += [(mod, base + "_regs", "external-regelingen-not-in-force", ctx, len(f1)),
                             (mod, base + "_nodes", "external-dangling", ctx, len(f2)),
                             (mod, base + "_repealed", "external-repealed-target", ctx, len(f3))]
        text = ["-- Generated by tools/generate.py. Do not edit."] + [f"import {i}" for i in sorted(imps)] + \
               [hdr, "namespace NlLaw.C", "open NlLaw", "noncomputable section"] + out + ["end", "end NlLaw.C", ""]
        open(os.path.join(ROOT, "NlLaw", "C", mod + ".lean"), "w").write("\n".join(text))

    with open(os.path.join(ROOT, "NlLaw.lean"), "w") as f:
        f.write("-- Generated by tools/generate.py. Root module: imports every generated module.\n")
        f.write("import NlLaw.Basic\nimport NlLaw.Index\n")
        for k in range(len(shards)):
            f.write(f"import NlLaw.D.D{k:05d}\n")
        for k in range(len(cshards)):
            f.write(f"import NlLaw.C.C{k:05d}\n")

    write_results(parsed, checked, rows, theorems, index, shards, cshards)


_live_cache = {}


def node_live(parsed, R, rid, code):
    m = _live_cache.get(rid)
    if m is None:
        m = _live_cache[rid] = {c: parsed[rid]["nodes"][i][3] for i, c in enumerate(R.codes[rid])}
    return m[code]


# ---------------------------------------------------------------- results


MD_ROWS = 3000  # rows per section in dangling-refs.md; the CSV has all of them


def gz_text(path):
    """Text-mode gzip with a fixed header (no mtime, no file name), so regenerating
    unchanged data gives byte-identical files."""
    raw = open(path, "wb")
    gz = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0)
    import io

    class W(io.TextIOWrapper):
        def close(self):
            super().close()
            raw.close()
    return W(gz, encoding="utf-8", newline="")


def write_dangling_md(res, bad, counts):
    """Human-readable report. Per context, the classes are listed apart: a missing target
    node (the dangling headline), a target regeling no longer in force, a malformed CELEX
    number. Same numbers as counts.json."""
    lt = counts["results_law_text"]
    n = lambda x: f"{x:,}"
    esc = lambda s: (s or "").replace("|", "\\|")
    md = ["# Dangling and broken tagged references", "",
          f"Generated by `tools/generate.py` from the BWB toestanden in force on {DATE}. "
          "Same numbers as [`counts.json`](counts.json).", "",
          f"**This page shows at most {n(MD_ROWS)} rows per section.** Every row is in "
          "[`dangling-refs.csv.gz`](dangling-refs.csv.gz) (gzipped CSV, one row per reference).", "",
          f"**Headline: {n(counts['dangling_refs_total_law_text'])} dangling references in the enacted text** "
          f"({n(lt['internal_dangling'])} internal + {n(lt['external_dangling_node'])} external): "
          "the target regeling is in force but has no such artikel or structural node. "
          "Each is in a fault list proved by the Lean kernel (see `theorems.csv.gz`).", "",
          f"Not counted in the headline: {n(lt['external_target_not_in_force'])} references in the enacted text "
          "to a regeling that is no longer in force (mostly deliberate: transitional law), references in "
          "the preamble, in quoted amending text and in editorial notes, and malformed CELEX numbers "
          "(a form check, not kernel-checked).", ""]
    classes = (("dangling", None, "Dangling: target node missing"),
               ("dangling-regelingen", None, "Target regeling no longer in force (not dangling)"),
               ("form-bad", None, "Malformed EU CELEX number (form check only)"))
    for ctx, title in (("law", "In the enacted text"),
                       ("preamble", "In the aanhef / considerans (legal basis as at enactment)"),
                       ("quoted", "Inside quoted amending text (belongs to another law; not a fault of the host)"),
                       ("note", "Inside editorial notes (not law text)")):
        md += [f"## {title}", ""]
        for status, _, sub in classes:
            sel = [r for r in bad if r["ctx"] == ctx and r["status"] == status]
            if not sel:
                continue
            head = f"### {sub}: {n(len(sel))}"
            if status == "dangling":
                ni = sum(1 for r in sel if r["class"] == "internal")
                head += f" ({n(ni)} internal + {n(len(sel) - ni)} external)"
            md += [head, ""]
            if len(sel) > MD_ROWS:
                md += [f"First {n(MD_ROWS)} of {n(len(sel))} rows; the rest are in the CSV.", ""]
            md += ["| Regeling | Site | Reference text | Target | Why it fails |", "|---|---|---|---|---|"]
            for r in sel[:MD_ROWS]:
                md.append(f"| [{esc(r['citeertitel'])[:60]}]({r['link']}) ({r['host']}) | {esc(r['site'])} | "
                          f"{esc(r['text'])[:90]} | {esc(r['target'])} | {esc(r['reason'])} |")
            md.append("")
    open(os.path.join(res, "dangling-refs.md"), "w").write("\n".join(md))


def write_results(parsed, checked, rows, theorems, index, shards, cshards):
    res = os.path.join(ROOT, "results")
    os.makedirs(res, exist_ok=True)
    types = collections.Counter(parsed[r]["meta"]["type"] for r in checked)
    art_live = art_rep = struct_live = struct_rep = nodes_quoted = 0
    subs = collections.Counter()
    for r in checked:
        for n in parsed[r]["nodes"]:
            if n[0] == "artikel":
                if n[3]: art_live += 1
                else: art_rep += 1
            else:
                if n[3]: struct_live += 1
                else: struct_rep += 1
        subs.update(parsed[r]["counts"])
    nodes_quoted = subs.get("nodes_quoted", 0)
    C = collections.Counter()
    for row in rows:
        C[(row["class"], row["ctx"], row["status"])] += 1

    def cnt(cls, ctx=None, status=None):
        return sum(v for (c, x, s), v in C.items() if c == cls and (ctx is None or x == ctx) and (status is None or s == status))

    counts = {
        "date": DATE,
        "source": "KOOP Basiswettenbestand via SRU (zoekservice.overheid.nl) + repository.officiele-overheidspublicaties.nl",
        "regelingen_in_force_sru": len(index["regs"]),
        "regelingen_in_force_by_prefix": dict(sorted(collections.Counter(r["id"][:4] for r in index["regs"]).items())),
        "regelingen_checked": len(checked),
        "regelingen_checked_by_type": dict(sorted(types.items(), key=lambda x: -x[1])),
        "regelingen_data_only": len(parsed) - len(checked) if len(parsed) > len(checked) else 0,
        "articles_live": art_live,
        "articles_repealed_placeholders": art_rep,
        "structural_nodes_live": struct_live,
        "structural_nodes_repealed_placeholders": struct_rep,
        "nodes_inside_quoted_amending_text": nodes_quoted,
        "amending_articles": subs.get("amending_articles", 0),
        "subdivisions_live": subs.get("sub_live", 0),
        "subdivisions_in_repealed_articles": subs.get("sub_repealed", 0),
        "subdivisions_in_quoted_text": subs.get("sub_quoted", 0),
        "tagged_references_total": len(rows),
        "checked_by_kernel": {
            "internal": cnt("internal") - cnt("internal", status="whole-regelingen"),
            "internal_whole_regelingen_links": cnt("internal", status="whole-regelingen"),
            "external": cnt("external"),
        },
        "results_law_text": {
            "internal_dangling": cnt("internal", "law", "dangling"),
            "internal_to_repealed_placeholder": cnt("internal", "law", "repealed-target"),
            "external_dangling_node": cnt("external", "law", "dangling"),
            "external_target_not_in_force": cnt("external", "law", "dangling-regelingen"),
            "external_to_repealed_placeholder": cnt("external", "law", "repealed-target"),
            "external_target_not_in_build": cnt("external", "law", "not-in-build"),
        },
        "results_preamble": {
            "references": cnt("internal", "preamble") + cnt("external", "preamble"),
            "internal_dangling": cnt("internal", "preamble", "dangling"),
            "external_dangling_node": cnt("external", "preamble", "dangling"),
            "external_target_not_in_force": cnt("external", "preamble", "dangling-regelingen"),
        },
        "results_quoted_amending_text": {
            "references": cnt("internal", "quoted") + cnt("external", "quoted"),
            "internal_dangling": cnt("internal", "quoted", "dangling"),
            "external_dangling_node": cnt("external", "quoted", "dangling"),
            "external_target_not_in_force": cnt("external", "quoted", "dangling-regelingen"),
        },
        "results_editorial_notes": {
            "references": cnt("internal", "note") + cnt("external", "note"),
            "internal_dangling": cnt("internal", "note", "dangling"),
            "external_dangling_node": cnt("external", "note", "dangling"),
            "external_target_not_in_force": cnt("external", "note", "dangling-regelingen"),
        },
        "not_checkable_tags": {
            "untargeted_empty_doc": cnt("untargeted-empty"),
            "untargeted_doc_onbekend": cnt("untargeted-onbekend"),
            "eu_celex": cnt("eu-celex"),
            "eu_celex_malformed": cnt("eu-celex", status="form-bad"),
            "other_links": cnt("other-link"),
        },
        "regelingen_not_checked": sorted({r["id"] for r in index["regs"]} - set(checked)),
        "lean": {"data_modules": len(shards), "check_modules": len(cshards), "theorems": len(theorems)},
    }
    # Headline: a reference whose target node does not exist. References to a regelingen
    # that is no longer in force are a separate class (most are deliberate: transitional law).
    counts["dangling_refs_total_law_text"] = (counts["results_law_text"]["internal_dangling"] +
                                              counts["results_law_text"]["external_dangling_node"])
    counts["refs_to_regelingen_not_in_force_law_text"] = counts["results_law_text"]["external_target_not_in_force"]
    tx = os.path.join(res, "textual-counts.json")
    if os.path.exists(tx):
        counts["textual_citations"] = json.load(open(tx))
    json.dump(counts, open(os.path.join(res, "counts.json"), "w"), indent=2, ensure_ascii=False)

    fields = ["host", "citeertitel", "site", "ctx", "class", "status", "reason", "text", "target", "doc", "link"]
    bad = [r for r in rows if r["status"] in ("dangling", "dangling-regelingen", "form-bad")]
    for r in bad:
        r["citeertitel"] = parsed[r["host"]]["meta"]["citeertitel"] or parsed[r["host"]]["meta"]["title"]
    order = {"dangling": 0, "dangling-regelingen": 1, "form-bad": 2}
    bad.sort(key=lambda r: (["law", "preamble", "quoted", "note"].index(r["ctx"]), order[r["status"]], r["host"], r["site"]))
    with gz_text(os.path.join(res, "dangling-refs.csv.gz")) as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(bad)
    with gz_text(os.path.join(res, "all-tagged-refs.csv.gz")) as f:
        wr = csv.DictWriter(f, fieldnames=fields + ["tag"], extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)
    with gz_text(os.path.join(res, "theorems.csv.gz")) as f:
        wr = csv.writer(f)
        wr.writerow(["module", "theorem", "class", "context", "faults"])
        wr.writerows(theorems)
    write_dangling_md(res, bad, counts)
    print(json.dumps(counts, indent=1, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["parse", "emit", "all"])
    ap.add_argument("--ids", nargs="*", default=[])
    ap.add_argument("--check-ids", nargs="*", default=[])
    a = ap.parse_args()
    index = json.load(open(os.path.join(CACHE, f"index-{DATE}.json")))
    if a.cmd in ("parse", "all"):
        cmd_parse(set(a.ids), index)
    if a.cmd in ("emit", "all"):
        cmd_emit(set(a.check_ids), index)


if __name__ == "__main__":
    main()
