# Reproduce from scratch

Everything generated here comes from the official BWB open data (CC0). Nothing about the law
is typed by hand; only the conversion code is.

What you need: Linux or macOS, Python 3.12 (standard library only), `curl`, about 10 GB of
free disk (Lean toolchain 3.1 GB, build output up to 5.4 GB, download cache 0.5 GB) and 4 GB
of RAM per Lean worker to be safe. No Mathlib.

## 1. Toolchain

```sh
# Lean via elan, installed in ~/.elan (no sudo). The version is pinned in lean-toolchain.
curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh -o /tmp/elan-init.sh
sh /tmp/elan-init.sh -y --default-toolchain none --no-modify-path
export PATH="$HOME/.elan/bin:$PATH"
elan toolchain install "$(cat lean-toolchain)"      # leanprover/lean4:v4.36.0
```

## 2. Check the committed results without downloading anything

The generated Lean files and results are committed, so you can check them straight away:

```sh
python3 -I tools/check_lean_source.py                  # no sorry / native_decide / axioms
python3 -I tools/check_counts.py                       # counts.json agrees with the CSVs
python3 -I tools/smoke_modules.py | xargs lake build   # five key laws, about 8 minutes
sh tools/build.sh                                      # everything, about 2 hours
```

## 3. Download (about 6.5 hours, at one request per second)

```sh
mkdir -p logs
python3 -I tools/fetch.py list --date 2026-12-09     # SRU: 23 pages, the versions in force
mkdir -p .cache/bwbidlist && curl -sS -o .cache/bwbidlist/BWBIdList.xml.zip \
  https://zoekservice.overheid.nl/BWBIdService/BWBIdList.xml.zip
nohup python3 -I tools/fetch.py get --date 2026-12-09 --all > logs/fetch-all.log 2>&1 &
# just the pilot: python3 -I tools/fetch.py get --date 2026-12-09 --ids BWBR0001840 BWBR0005291 BWBR0005288
```

Resumable: rerun the same command and it skips what is cached. Set `DLL_CONTACT` to put a
contact address in the User-Agent. Downloads go to `.cache/xml/<id>/<version>.xml.gz`
(git-ignored).

The query asks which version was in force on `--date`, and the repository keeps old versions,
so a later run with `--date 2026-12-09` should select the same versions. This has not been
tested yet.

**Later (not set up):** the gzipped XML cache (about 250 MB of files) is to be hosted in an
object store such as a Cloudflare R2 bucket, with checksums, so this step becomes a single
download. See [ROADMAP.md](ROADMAP.md).

## 4. Generate

```sh
python3 -I tools/generate.py parse      # XML -> .cache/parsed/<id>.json.gz          (~3 min)
python3 -I tools/textual.py             # textual citations -> results/textual-*      (~4 min)
python3 -I tools/generate.py emit       # -> NlLaw/Index.lean, NlLaw/D, NlLaw/C, results/ (~1 min)
python3 -I tools/render_readme.py       # README.md from tools/README.template.md + results/
# pilot only: python3 -I tools/generate.py emit --check-ids BWBR0001840 BWBR0005291 BWBR0005288
```

The snapshot date is fixed in `tools/generate.py` (`DATE`). Generation is deterministic:
regenerating from the same cache gives byte-identical files (the gzip headers carry no
timestamp). `sh tools/run-all.sh` runs steps 4 and 5 in one go once the download is done.

## 5. Build and check

```sh
sh tools/build.sh                                   # = LEAN_NUM_THREADS=2 lake build
python3 -I tools/build_stats.py logs/build-full.log # if you logged it there: results/build.json
```

Lake 5 has no `-j` flag; `LEAN_NUM_THREADS` sets the size of its job pool. Where a systemd user
session exists, `tools/build.sh` also caps the build at 9 GB of memory. The build passes only
if every `decide +kernel` theorem holds, that is, if every stated fault list is exactly right.

The last measured full build is in [`results/build.json`](results/build.json).

Disk: Lean also writes C code for every module under `.lake/build/ir` (about 1.9 GB) that the
checks never use. You can delete it after a successful build, but then the next `lake build`
rebuilds everything.
