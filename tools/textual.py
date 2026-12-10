#!/usr/bin/env python3
"""Textual (untagged) citations: a separate, executable, heuristic class.

Finds citations written in plain words that carry no intref/extref tag, for example
"artikel 3:40 BW", "artikel 2, derde lid", "artikelen 4 tot en met 7 van de Wet op de
huurtoeslag", resolves them to a regelingen in force, and checks that the cited artikel
exists there. This is a program, not a proof: no Lean is generated for this class, and its
numbers are never added to the tagged (kernel-checked) totals.

Rules (documented in README):
  * Text is taken from the enacted text of the host only: editorial notes (redactie,
    opmerkingen-inhoud, meta-data) and quoted amending text are skipped, and the words
    inside tagged references are blanked out so a tagged reference is never counted twice.
  * Number: 12, 12a, 3:40, 7:610a, 2.1, 2.1.3a, 76a bis / ter / quater.
  * Lists and ranges: "artikelen 3, 4 en 5" gives three citations; "4 tot en met 7" and
    "4 t/m 7" are split into their two end points (the numbers between are not enumerated,
    because numbering is not dense: 4, 4a, 5 ...).
  * Target: an abbreviation right after the number ("3:40 BW", "6:162 BW", "8:72 Awb") via the
    official BWBIdList abbreviations (BW by book: "3:40 BW" -> Boek 3); or "van de/het/der
    <citeertitel>" via the longest in-force citeertitel that the text starts with; "van deze
    wet / dit besluit / deze regeling" and a bare number -> the host itself. Anything else
    after "van" ("van de wet", "van die wet", "van het Verdrag ...") is unresolved: it is
    counted, not checked.
"""
import collections, csv, glob, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate as G  # noqa: E402

ROOT, CACHE = G.ROOT, G.CACHE
LATIN = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies|undecies|duodecies|terdecies|quaterdecies|quindecies)"
NR = rf"\d+(?::\d+)*[a-z]*(?:\.\d+[a-z]*)*(?:\s?{LATIN})?"
ORD = r"(?:eerste|tweede|derde|vierde|vijfde|zesde|zevende|achtste|negende|tiende|elfde|twaalfde|\w+tiende|\w+ste)"
LID = rf"(?:,?\s+(?:{ORD}(?:\s*(?:,|en|tot en met)\s*{ORD})*\s+(?:lid|leden)|lid\s+\d+))?"
SEP = r"(?:\s*,\s*|\s+en\s+|\s+of\s+|\s+tot\s+en\s+met\s+|\s+t/m\s+|\s*-\s*)"
CIT = re.compile(rf"\b(?P<w>[Aa]rtikel(?:en)?|[Aa]rt\.|[Aa]rtt\.)\s+(?P<nrs>{NR}{LID}(?:{SEP}{NR}{LID})*)")
SELF = re.compile(r"^\s*,?\s*van\s+(?:deze|dit|de(?:ze)?\s+)?\s*(?:wet|besluit|regeling|verordening|reglement|code|rijkswet|algemene maatregel van bestuur)\b(?!\s+[a-z]*\s*[A-Z])", re.I)
SELF2 = re.compile(r"^\s*,?\s*van\s+(?:deze|dit)\s+(?:wet|besluit|regeling|rijkswet|reglement|verordening)\b", re.I)
VAN = re.compile(r"^\s*,?\s*(?:van|uit|in)\s+(?:de|het|der)\s+", re.I)
ABBR = re.compile(r"^\s*,?\s*(?:van\s+(?:de|het)\s+)?(?P<a>[A-Z][A-Za-z]{0,10}(?:\s?\d{4})?)\b(?![-/])(?!\s+[A-Z0-9])")
BLANK = "░"
# One citation clause = "artikel(en)" then tokens: article numbers, qualifiers
# (", eerste lid", "aanhef en onderdeel b", "onder 2°", "punt 44", "derde volzin"),
# separators (",", "en", "of", "tot en met", "t/m", "-"), and repeated "artikel".
DES = r"(?-i:\d+[a-z]{0,3}°?\.?|[a-z]{1,2}°?\.?|[ivx]{1,5}\.?)(?![\w°])"
QUAL_TOK = re.compile(rf"""\s*,?\s*(?:
      (?:{ORD}|\d+(?:e|de|ste))(?:\s*(?:,|en|of|tot\s+en\s+met)\s*(?:{ORD}|\d+(?:e|de|ste)))*\s+(?:lid|leden|volzin|volzinnen|zin|alinea|gedachtestreepje)(?:\s+{LATIN})?(?:\s+\d+)?
    | leden\s+\d+\s?\w*(?:\s*(?:,|en|tot\s+en\s+met)\s*\d+\s?\w*)*
    | n°\.?\s*\d+ | no\.\s*\d+
    | en\s+volgende
    | lid\s+\d+\w*
    | aanhef
    | (?:subonderdeel|subonderdelen|onderdeel|onderdelen|onder|sub|punt|punten|letter|ten\s+(?:eerste|tweede|derde))\s+{DES}(?:\s*(?:,|en|of|tot\s+en\s+met)\s*{DES})*
    | \d+°\.?
    | met\s+uitzondering\s+van\s+(?:de|het)\s+\w+\s+(?:lid|alinea|volzin|onderdeel\s+\w+)
    )""", re.X | re.I)
SEP_TOK = re.compile(r"\s*(?:,\s*(?:en|of)\b|,|\ben\b|\bjo\.|\bjuncto\b|\bj°|\bof\b|\bdan\s+wel\b|\bonderscheidenlijk\b|\btot\s+en\s+met\b|\bt/m\b|-|–)\s*", re.I)
ART_TOK = re.compile(r"\s*(?:[Aa]rtikel(?:en)?|[Aa]rtt?\.)\s+")
NR_TOK = re.compile(rf"\s*({NR})(?![\w:°])")
FOREIGN = re.compile(r"^\s*,?\s*(?:van|uit|in|der|des|dier|bij|daarvan|daarin|hiervan|daarbij|jo\.?|juncto)\b|^\s*,?\s*(?:van\s+)?(?:die|dat|dezelfde|voornoemde|genoemde|eerstgenoemde|laatstgenoemde|bedoelde)\b", re.I)


def scan_clause(text, pos):
    """From just after the first 'artikel(en) ', collect article numbers; return (nrs, end)."""
    nrs, last_good = [], pos
    while True:
        m = NR_TOK.match(text, pos)
        if not m:
            break
        nrs.append(m.group(1))
        pos = last_good = m.end()
        while True:
            q = QUAL_TOK.match(text, pos)
            if q and q.end() > pos:
                pos = last_good = q.end()
                continue
            break
        s = SEP_TOK.match(text, pos)
        if not s or s.end() == pos:
            break
        pos = s.end()
        a = ART_TOK.match(text, pos)
        if a:
            pos = a.end()
        # a qualifier can also follow a separator ("31 en 32, eerste lid, derde lid, en vijfde lid")
        while True:
            q = QUAL_TOK.match(text, pos)
            if q and q.end() > pos:
                pos = last_good = q.end()
                s = SEP_TOK.match(text, pos)
                if s and s.end() > pos:
                    pos = s.end()
                continue
            break
    return nrs, last_good


# A bare citation is taken to point at the host only when the word before "artikel" is an
# ordinary lead-in word (or there is none). A name, year, bracket or other token there
# usually means the cited law was named first ("Grondslag: Mediawet art. 134").
LEAD_IN = set("""in bij van op krachtens ingevolge overeenkomstig volgens aan met de het een dat die onder uit
als tot voor door na naar tegen zonder ter ten om wat waarin waarbij waarop zoals of en dan wel noch ook
bedoeld bedoelde genoemd vermeld omschreven gesteld gegeven bepaalde bepaald neergelegd opgenomen
vastgesteld voorzien geregeld toepassing grond grondslag artikelen artikel volgend volgende eerste
tweede derde laatste dit deze is zijn wordt worden kan kunnen mag moet geldt gelden blijft blijven
voldoet hun haar zijn diens welke wie waarvan alsmede alsook respectievelijk onderscheidenlijk
onverminderd behoudens uitgezonderd behalve buiten binnen sub""".split()) - {"grondslag", "toepassing", "grond"}


# Bare citations are only taken as pointing at the host in these regelingen types. In
# treaties, circulaires, beleidsregels, selectielijsten, zbo/pbo regelingen a bare
# "artikel 12" usually belongs to a law discussed in the text (measured on a sample).
BARE_TYPES = {"wet", "AMvB", "KB", "rijkswet", "rijksKB", "rijksAMvB", "ministeriele-regeling",
              "wet-BES", "AMvB-BES", "ministeriele-regeling-BES"}


def scheme(nr):
    """Numbering scheme of an artikel number: colon (3:40), dotted (2.1), or plain (12a)."""
    return "colon" if ":" in nr else ("dot" if re.search(r"\d\.\d", nr) else "plain")


def law_text_blocks(root):
    """Yield (site_index_in_document_order_of_nodes, text) for enacted-text paragraphs."""
    out = []

    def walk(e, node_i, counter, quoted, noted):
        k = G.node_kind(e) if not noted else None
        if k and not quoted:
            counter[0] += 1
            node_i = counter[0] - 1
        if e.tag in ("al", "li.nr") and not quoted and not noted:
            parts = [e.text or ""]
            for c in e:
                if c.tag in ("intref", "extref"):
                    parts.append(BLANK * 3)
                elif c.tag not in G.NOTE_TAGS:
                    parts.append(raw_text(c))
                parts.append(c.tail or "")
            out.append((node_i, re.sub(r"\s+", " ", "".join(parts))))
            return
        for c in e:
            walk(c, node_i, counter, quoted or G.is_quote_tag(c.tag), noted or c.tag in G.NOTE_TAGS)
    walk(root, -1, [0], False, False)
    return out


def raw_text(e):
    parts = [e.text or ""]
    for c in e:
        if c.tag in ("intref", "extref"):
            parts.append(BLANK * 3)
        elif c.tag not in G.NOTE_TAGS:
            parts.append(raw_text(c))
        parts.append(c.tail or "")
    return "".join(parts)


def main():
    idx = json.load(open(os.path.join(CACHE, f"index-{G.DATE}.json")))
    in_force = {r["id"] for r in idx["regs"]}
    info = G.load_bwbidlist()
    parsed = {}
    for p in glob.glob(os.path.join(CACHE, "parsed", "*.json.gz")):
        rid = os.path.basename(p)[:-8]
        if rid in in_force:
            with gzip.open(p, "rt", encoding="utf-8") as f:
                d = json.load(f)
            parsed[rid] = {"arts": {n[1]: n[3] for n in d["nodes"] if n[0] == "artikel"},
                           "nodes": d["nodes"], "title": d["meta"]["citeertitel"] or d["meta"]["title"],
                           "type": d["meta"].get("type", "")}
    # titles and abbreviations of regelingen in force
    titles = collections.defaultdict(list)
    abbr = {}
    bw_books = {}
    for rid in sorted(in_force):  # sorted: same-length titles must tie-break the same way every run
        i = info.get(rid)
        if not i:
            continue
        for t in sorted(set(filter(None, i["citeertitels"] + [i["titel"]]))):
            t = t.strip().lower()
            if len(t) >= 6:
                titles[t.split()[0]].append((t, rid))
        for a in i["afkortingen"]:
            abbr.setdefault(a.strip(), set()).add(rid)
        m = re.match(r"burgerlijk wetboek boek (\d+a?)$", (i["citeertitels"] or [""])[0].strip().lower())
        if m:
            bw_books[m.group(1)] = rid
    for k in titles:
        titles[k].sort(key=lambda x: (-len(x[0]), x[0], x[1]))
    abbr = {a: next(iter(s)) for a, s in abbr.items() if len(s) == 1}

    hosts = sorted(set(sys.argv[1:]) & set(parsed)) if len(sys.argv) > 1 else sorted(parsed)
    C = collections.Counter()
    faults = []
    for rid in hosts:
        path = glob.glob(os.path.join(CACHE, "xml", rid, "*.xml.gz"))[0]
        root = ET.fromstring(gzip.open(path).read())
        nodes = parsed[rid]["nodes"]
        host_schemes = collections.Counter(scheme(a) for a in parsed[rid]["arts"])
        host_type = parsed[rid]["type"]
        for site_i, text in law_text_blocks(root):
            if re.fullmatch(r"\s*[Aa]rtikel\s+\S+\s*", text):
                C["skipped_heading_like"] += 1      # a bare "Artikel 28" line: a heading, not a citation
                continue
            done_until = -1
            for m in re.finditer(r"\b(?:[Aa]rtikel(?:en)?|[Aa]rtt?\.)\s+(?=\d)", text):
                if m.start() < done_until:
                    continue                      # inside a list already scanned
                nrs, end = scan_clause(text, m.end())
                done_until = end
                if end - m.start() >= 0.8 * len(text.strip()):
                    C["skipped_citation_only_cell"] += len(nrs)   # a cell/line that is only a citation (tables)
                    continue
                if not nrs:
                    continue
                rest = text[end:end + 300]
                target, how = None, ""
                am = ABBR.match(rest)
                if SELF2.match(rest):
                    target, how = rid, "named-self"
                elif VAN.match(rest):
                    low = rest[VAN.match(rest).end():].lower()
                    fw = low.split()[0] if low.split() else ""
                    for t, trid in titles.get(fw, []):
                        if low.startswith(t) and not (len(low) > len(t) and low[len(t)].isalnum()):
                            target, how = trid, "named-title"
                            break
                    if not target:
                        how = "unresolved-van"
                elif am and (am.group("a") in abbr or am.group("a") == "BW"):
                    a = am.group("a")
                    if a == "BW":
                        bk = nrs[0].split(":")[0] if ":" in nrs[0] else None
                        target = bw_books.get(bk) if bk else None
                        how = "named-abbr" if target else "unresolved-abbr"
                    else:
                        target, how = abbr[a], "named-abbr"
                elif FOREIGN.match(rest) or rest.startswith(BLANK):
                    how = "unresolved-van"
                else:
                    clause = re.split(r"(?<!\bno)(?<!n°)(?<!\d°)[;.:](?!\d)", rest, maxsplit=1)[0][:250]
                    before = text[max(0, m.start() - 40):m.start()].lower()
                    prev = re.findall(r"[\w’'()\]\[\u2591]+|[,;:.()]", text[max(0, m.start() - 60):m.start()])
                    while prev and prev[-1] in (",", "(", ":", ";"):
                        prev = prev[:-1]                  # look past a comma: "Wet X, art. 4"
                    prev_word = prev[-1].lower() if prev else ""
                    if prev_word and prev_word not in LEAD_IN:
                        how = "unresolved-preceding-name"   # "Mediawet art. 134", "Stilligregeling 1986, art. 4"
                    elif re.search(r"\b(?:van|der|des|dier|uit|bij|daarvan|daarin|jo|juncto)\b|\b[A-Z]{2,}\b|\b[A-Z][a-z]\b", clause) or BLANK in clause or \
                            BLANK in re.split(r"[.;:]\s", text[max(0, m.start() - 150):m.start()])[-1] or \
                            host_type not in BARE_TYPES or \
                            re.search(r"(?:genoemde?|voormelde?|vermelde?|zelfde|dat|die|dezelfde|geldende|oude|vorige|toenmalige)\s*$", before):
                        how = "unresolved-trailing"   # a law may be named later in the clause
                    elif re.match(r"^\s*,?\s*(?:[A-Z]|[Rr]ichtlijn|[Vv]erordening|[Vv]erdrag|[Bb]esluit|[Ww]et)", rest):
                        how = "unresolved-named"      # a name follows that is not a known citeertitel
                    else:
                        target, how = rid, "bare"
                for nr in nrs:
                    nr = G.norm_nr(nr)
                    if how == "bare" and host_schemes and host_schemes[scheme(nr)] == 0:
                        C["found"] += 1; C["found_bare"] += 1; C["unresolved"] += 1
                        C["unresolved_bare_scheme_differs"] += 1   # "92" in a law numbered "1:1": not the host's
                        continue
                    C["found"] += 1
                    C["found_" + ("bare" if how == "bare" else "named")] += 1
                    if target is None:
                        C["unresolved"] += 1
                        continue
                    if target not in parsed:
                        C["resolved_target_not_in_build"] += 1
                        continue
                    C["resolved"] += 1
                    arts = parsed[target]["arts"]
                    if nr not in arts and re.match(r"^\d+[A-Z]?:", nr) and nr.split(":", 1)[1] in arts:
                        nr = nr.split(":", 1)[1]          # "1:26 BW": Boek 1 stores the artikel as "26"
                    if nr in arts:
                        C["ok" if arts[nr] else "ok_repealed_target"] += 1
                    else:
                        C["faults"] += 1
                        C["faults_" + ("bare" if how == "bare" else "named")] += 1
                        site = G.site_label({"nodes": nodes}, site_i, "") if site_i >= 0 else "regeling"
                        faults.append({"host": rid, "citeertitel": parsed[rid]["title"], "site": site,
                                       "how": how, "target": target, "target_title": parsed[target]["title"],
                                       "artikel": nr,
                                       "context": text[max(0, m.start() - 60):end + 80].replace(BLANK * 3, "[tagged]"),
                                       "link": G.wetten_link(rid, nodes[site_i] if site_i >= 0 else None)})
    res = os.path.join(ROOT, "results")
    out = dict(C)
    out["hosts_scanned"] = len(hosts)
    out["note"] = ("Executable heuristic, not kernel-checked; never merged into the tagged totals. "
                   "'faults' are unverified candidates: see results/textual-precision.json.")
    pp = os.path.join(res, "textual-precision.json")
    if os.path.exists(pp):
        out["precision"] = json.load(open(pp))["precision_range"]
    json.dump(out, open(os.path.join(res, "textual-counts.json"), "w"), indent=2)
    with G.gz_text(os.path.join(res, "textual-faults.csv.gz")) as f:
        w = csv.DictWriter(f, fieldnames=list(faults[0].keys()) if faults else ["host"])
        w.writeheader()
        w.writerows(faults)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
