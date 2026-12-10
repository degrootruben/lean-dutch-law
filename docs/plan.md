# Plan: Dutch national law in Lean 4

## Sources (decided after research, 2026-12-09)

- **List of in-force regelingen**: KOOP SRU service `zoekservice.overheid.nl/sru/Search`,
  `x-connection=BWB`, query `overheidbwb.geldigheidsdatum=2026-12-09`: 22,378 records,
  one toestand per BWB id (18,774 BWBR, 3,602 BWBV treaties, 2 BWBW). 23 pages of 1000.
- **Toestand XML**: `locatie_toestand` of each record on
  `repository.officiele-overheidspublicaties.nl/bwb/...`. One request per regelingen,
  1 req/s, cached gzipped in `.cache/xml/`, never fetched twice.
- **Why not the bulk dump**: the BWB "basisset" (all ~100k toestanden, 14 GB zipped,
  160 GB unzipped) is only sent on request via a Logius contact form, handled once a
  month. It needs a human, a week's wait, and twice the disk budget. The documented way
  to keep a copy current is exactly SRU + HTTPS per toestand, so that is what we use.
- **BWBIdList** (`zoekservice.overheid.nl/BWBIdService/BWBIdList.xml.zip`, one 3.7 MB
  file): every BWB id ever issued, with expiry date, citeertitels and abbreviations.
  Used to classify external targets (expired vs. unknown id) and resolve textual
  citations ("Awb", "Wet op de ...").
- Licence: data.overheid.nl lists the dataset as CC0 1.0.

## Model (see README for the final version)

- One Lean `Reg` value per regelingen: id, soort, title, citeertitel, toestand date, and
  its structure as a balanced binary tree of `Node`s (boek, deel, titeldeel, hoofdstuk,
  afdeling, paragraaf, artikel, bijlage, ...), each with its number, its parent, whether it
  is vervallen, and its leden/onderdelen as compact text. Article text stays out of Lean.
- Tagged references (`intref`, `extref`) carry their target's position (a heap code in the
  tree) and the target kind+number from the `jci` link. The kernel looks up the position
  (log depth) and compares; `decide +kernel` proves the exact fault list per regelingen.
- Classes, never merged: internal / external-BWB / untargeted tags (`doc=""`,
  `doc="onbekend"`) / EU CELEX (form check only) / refs in editorial notes or quoted
  amending text / textual (untagged) citations (Python heuristic, executable only).

## Phases

1. Pilot: Grondwet, BW Boek 3 (BWBR0005291), BW Boek 5 (BWBR0005288). Note: the brief
   listed BWBR0005288 as Boek 3; SRU says it is Boek 5. End-to-end, hand-check faults.
2. Scale: all 22,378. Fetch in the background (~6.5 h at 1 req/s), generate, build `-j2`.

## Constraints

Disk: stop under 20 GB free. RAM: 15 GB shared, build -j2, shards bounded. Local git only.
