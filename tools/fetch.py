#!/usr/bin/env python3
"""Fetch the current toestand (consolidated version) of BWB regulations.

Source: KOOP / Logius Basiswettenbestand (BWB), open data, CC0.
  * list:  SRU service https://zoekservice.overheid.nl/sru/Search (x-connection=BWB),
           query overheidbwb.geldigheidsdatum=<DATE>, pages of 1000 records.
  * get:   the toestand XML at the record's `locatie_toestand`
           (https://repository.officiele-overheidspublicaties.nl/bwb/...).

The full bulk set ("basisset", 14 GB zipped, every historical toestand) is only handed
out on request through a Logius contact form, once a month, and is far larger than this
project needs, so this script uses the documented SRU + HTTPS route instead.

Politeness: at most one request per second, backoff on 429/5xx, every response cached
under .cache/ and never fetched twice. User-Agent is a generic project name; set
DLL_CONTACT in the environment to append a contact address.

Usage:
  python3 tools/fetch.py list [--date YYYY-MM-DD]
  python3 tools/fetch.py get --ids BWBR0001840 BWBR0002656 ...
  python3 tools/fetch.py get --all
"""
import argparse, datetime, gzip, json, os, re, sys, time, urllib.parse, urllib.request, urllib.error
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache")
SRU = "https://zoekservice.overheid.nl/sru/Search"
UA = "lean-dutch-law research project (non-commercial; max 1 req/s)"
if os.environ.get("DLL_CONTACT"):
    UA += " contact: " + os.environ["DLL_CONTACT"]
NS = {
    "srw": "http://www.loc.gov/zing/srw/",
    "gzd": "http://standaarden.overheid.nl/sru",
    "dcterms": "http://purl.org/dc/terms/",
    "overheid": "http://standaarden.overheid.nl/owms/terms/",
    "bwb": "http://standaarden.overheid.nl/bwb/terms/",
}
_last = [0.0]

# The repository host publishes an IPv6 address that intermittently does not answer from
# here (connections hang in SYN-SENT); use IPv4 only.
import socket
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **k: _gai(host, port, socket.AF_INET, *a, **k)


def http_get(url, tries=6):
    delay = 5.0
    for attempt in range(tries):
        wait = 1.05 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                print(f"  HTTP {e.code}, backing off {delay:.0f}s: {url}", file=sys.stderr)
                time.sleep(delay); delay *= 2; continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            print(f"  network error {e}, backing off {delay:.0f}s", file=sys.stderr)
            time.sleep(delay); delay *= 2
    raise RuntimeError("giving up on " + url)


def sru_page(date, start, size=1000):
    path = os.path.join(CACHE, "sru", date, f"page-{start:06d}.xml.gz")
    if os.path.exists(path):
        with gzip.open(path, "rb") as f:
            return f.read()
    q = urllib.parse.urlencode({
        "operation": "searchRetrieve", "version": "1.2", "x-connection": "BWB",
        "query": f"overheidbwb.geldigheidsdatum={date}",
        "startRecord": str(start), "maximumRecords": str(size)})
    data = http_get(SRU + "?" + q)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return data


def t(el, path):
    x = el.find(path, NS)
    return x.text.strip() if x is not None and x.text else ""


def cmd_list(date):
    records, start, total = [], 1, None
    while True:
        root = ET.fromstring(sru_page(date, start))
        total = int(root.findtext("srw:numberOfRecords", "0", NS))
        recs = root.findall(".//srw:record", NS)
        for r in recs:
            g = r.find(".//gzd:gzd", NS)
            ok = g.find("gzd:originalData/bwb:meta", NS)
            records.append({
                "id": t(ok, "gzd:owmskern/dcterms:identifier"),
                "title": t(ok, "gzd:owmskern/dcterms:title"),
                "type": t(ok, "gzd:owmskern/dcterms:type"),
                "authority": t(ok, "gzd:owmskern/overheid:authority"),
                "toestand": t(ok, "gzd:bwbipm/bwb:toestand"),
                "start": t(ok, "gzd:bwbipm/bwb:geldigheidsperiode_startdatum"),
                "end": t(ok, "gzd:bwbipm/bwb:geldigheidsperiode_einddatum"),
                "zicht_start": t(ok, "gzd:bwbipm/bwb:zichtperiode_startdatum"),
                "zicht_end": t(ok, "gzd:bwbipm/bwb:zichtperiode_einddatum"),
                "url": t(g, "gzd:enrichedData/bwb:locatie_toestand"),
            })
        nxt = root.findtext("srw:nextRecordPosition", "", NS)
        print(f"  SRU page start={start}: {len(recs)} records (total {total})", file=sys.stderr)
        if not recs or not nxt:
            break
        start = int(nxt)
    # One toestand per BWB id: in force on `date` (start <= date <= end) and visible
    # (zicht period covers date); if several, the latest start date, then the highest
    # toestand suffix ("_0", "_1" ... are corrected re-issues of the same date).
    by_id = {}
    for r in records:
        if not (r["start"] <= date <= (r["end"] or "9999-12-31")):
            continue
        if r["zicht_start"] and not (r["zicht_start"] <= date <= (r["zicht_end"] or "9999-12-31")):
            continue
        m = re.search(r"/(\d{4}-\d\d-\d\d)_(\d+)/xml/", r["url"])
        key = (r["start"], int(m.group(2)) if m else -1)
        r["_key"] = key
        by_id.setdefault(r["id"], []).append(r)
    chosen, multi = [], 0
    for i, rs in sorted(by_id.items()):
        rs.sort(key=lambda r: r["_key"])
        if len(rs) > 1:
            multi += 1
        c = dict(rs[-1]); c.pop("_key"); c["candidates"] = len(rs)
        chosen.append(c)
    out = {"date": date, "sru_records": len(records), "sru_total": total,
           "ids": len(chosen), "ids_with_several_candidates": multi, "regs": chosen}
    path = os.path.join(CACHE, f"index-{date}.json")
    with open(path, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    print(f"{len(records)} SRU records, {len(chosen)} BWB ids in force on {date} "
          f"({multi} with several candidate toestanden) -> {path}")


def xml_path(rec):
    name = rec["url"].rsplit("/", 1)[-1]
    return os.path.join(CACHE, "xml", rec["id"], name + ".gz")


def cmd_get(date, ids, all_):
    idx = json.load(open(os.path.join(CACHE, f"index-{date}.json")))
    regs = {r["id"]: r for r in idx["regs"]}
    todo = list(regs) if all_ else ids
    missing = [i for i in todo if i not in regs]
    if missing:
        print("not in force on", date, ":", missing, file=sys.stderr)
    todo = [i for i in todo if i in regs]
    n_new = 0
    t0 = time.time()
    for k, i in enumerate(todo):
        p = xml_path(regs[i])
        if os.path.exists(p):
            continue
        d = os.path.dirname(p)
        # drop any older toestand of this id that is cached (only the current one is kept)
        if os.path.isdir(d):
            for old in os.listdir(d):
                os.remove(os.path.join(d, old))
        try:
            data = http_get(regs[i]["url"])
        except urllib.error.HTTPError as e:
            print(f"  {i}: HTTP {e.code} for {regs[i]['url']}", file=sys.stderr)
            with open(os.path.join(CACHE, "fetch-errors.log"), "a") as f:
                f.write(f"{i}\t{e.code}\t{regs[i]['url']}\n")
            continue
        os.makedirs(d, exist_ok=True)
        with gzip.open(p + ".tmp", "wb", compresslevel=9) as f:
            f.write(data)
        os.replace(p + ".tmp", p)
        n_new += 1
        if n_new % 200 == 0:
            el = time.time() - t0
            print(f"  {k+1}/{len(todo)} done, {n_new} new, {el/60:.1f} min", file=sys.stderr, flush=True)
    print(f"fetched {n_new} new toestanden; {len(todo)} requested")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "get"])
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--ids", nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.cmd == "list":
        cmd_list(a.date)
    else:
        cmd_get(a.date, a.ids, a.all)


if __name__ == "__main__":
    main()
