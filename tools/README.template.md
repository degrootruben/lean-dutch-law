# lean-dutch-law

[![VLRS](https://img.shields.io/endpoint?url=https%3A%2F%2Fvlrs.org%2Ffeed%2Fbadges%2Fnetherlands-dutch-law.json)](https://vlrs.org/feed/netherlands-dutch-law)

Every Dutch national regeling in force on {{date}}, from the Grondwet to ministeriële
regelingen and treaties, turned into Lean 4 data: its structure and its tagged
cross-references. The Lean proof checker then checks every tagged cross-reference and proves,
per regeling, the exact list of references that point at nothing.

> [!IMPORTANT]
> **This is not an official version of Dutch law.** It is a research project built from the
> government's open data, and it can contain errors. For the authoritative text, always use
> [wetten.overheid.nl](https://wetten.overheid.nl).

Every number on this page is filled in by `tools/render_readme.py` from
[`results/counts.json`](results/counts.json), which the generator writes. None is typed by hand.

## In one minute

- **{{regelingen_checked}}** regelingen checked ({{regelingen_in_force_sru}} in force; one
  could not be downloaded, see [Limits](#limits)).
- **{{articles_live}}** articles in force and **{{subdivisions_live}}** leden and onderdelen.
- **{{tagged_references_total}}** tagged cross-references. Of these, the Lean kernel checked
  **{{checked_by_kernel.internal}}** references within a regeling and
  **{{checked_by_kernel.external}}** to another regeling.
- **{{dangling_refs_total_law_text}} dangling references** in the law text: a reference
  to an artikel, hoofdstuk or other part that does not exist in the current version of the
  target. Of these, {{results_law_text.internal_dangling}} point within the same regeling and
  {{results_law_text.external_dangling_node}} to another one. Full list:
  [`results/dangling-refs.md`](results/dangling-refs.md).

## What is Lean, and why use it for law?

[Lean](https://lean-lang.org) is a *proof checker*: a program that accepts a claim only if
every step can be checked mechanically. Mathematicians use it to check proofs that are too
long to check by hand.

Here it does a much simpler job. A Dutch law is full of references: "zoals bedoeld in artikel
3:40 van het Burgerlijk Wetboek". The official dataset marks most of them with a link.
This project writes down the structure of every regeling (which boeken, hoofdstukken and
artikelen it has) and every such link as data. It then states, for each regeling, "these are
exactly the references that point at nothing". Lean checks that statement against the data.
If a single reference is missing from the list, or listed when it does resolve, the check
fails.

Why bother, when a script could do the same? A script could. The point is that the claim is
checked by a small, well-studied checker (the Lean kernel), not by trusting the program that
produced it, and the claims are public data that anyone can recheck.

It does **not** interpret law. Lean sees numbers and names, not meaning.

### What the check proves

- A reference that resolves points at a part of a regeling that **exists** in its current version.
- A reference listed as dangling points at a part that does **not** exist there.
- The lists are exact: no dangling reference is left out and none is added.

### What it does not prove

- That a resolving reference points at the provision the legislator **meant**. Pointing at
  artikel 12 when artikel 13 was meant passes.
- Anything about the meaning, the spirit or the fairness of a rule. Interpretation stays with
  people: lawyers, courts, the legislator.
- Anything about references that are not tagged in the official data. Plain-text citations
  are a separate heuristic (see [Textual citations](#textual-citations-a-heuristic-not-checked)),
  with a measured precision of only {{textual_citations.precision}}.
- That the official dataset itself is right. The check is only as good as KOOP's data.

## Results

References in the law text (the enacted text of each regeling), proved by the Lean kernel:

| Class | Count |
|---|---:|
| Within the same regeling, target missing | **{{results_law_text.internal_dangling}}** |
| To another regeling in force, target missing | **{{results_law_text.external_dangling_node}}** |
| **Dangling in total** | **{{dangling_refs_total_law_text}}** |
| To a regeling no longer in force (separate, not dangling) | {{results_law_text.external_target_not_in_force}} |
| To a repealed (`vervallen`) artikel, within the regeling | {{results_law_text.internal_to_repealed_placeholder}} |
| To a repealed (`vervallen`) artikel, in another regeling | {{results_law_text.external_to_repealed_placeholder}} |

**References to a regeling no longer in force are not counted as dangling.** Almost all sit in
invoeringswetten, transitional law and older regelingen that cite their predecessors on
purpose. The report gives the expiry date from the official BWBIdList for each.

References to a repealed artikel do resolve: the artikel is still in the data, marked
`vervallen`. Whether such a reference is an error is an open question
([SEED_ISSUES.md](SEED_ISSUES.md)).

Files:

- [`results/dangling-refs.md`](results/dangling-refs.md): readable list with links (at most
  3,000 rows per section).
- [`results/dangling-refs.csv.gz`](results/dangling-refs.csv.gz): every failing row.
- [`results/all-tagged-refs.csv.gz`](results/all-tagged-refs.csv.gz): every tagged
  reference with its class and status.
- [`results/theorems.csv.gz`](results/theorems.csv.gz): every theorem and its number of faults.
- [`results/counts.json`](results/counts.json): all the numbers.

### Checked by hand

Checked on wetten.overheid.nl on 2026-12-09. Following a link whose target exists lands on that artikel. For each of
these, the site falls back to the regeling's front page: it cannot find the target either.
The first five were also checked against the cached official XML.

1. *Besluit Buitengewone Rechtspleging* (BWBR0002008), art. 19: "artikel 120, eerste lid,
   van het Wetboek van Strafvordering". The current Sv has no artikel 120.
2. *Besluit invoering signalement-kaarten* (BWBR0001862), art. 1: "artikel 434 ... van het
   Wetboek van Strafrecht". The current Sr goes from 431 to 435.
3. *Wetboek van Militair Strafrecht* (BWBR0001869), art. 54: "248a" (Sr). Sr has no 248a.
4. *Uitvoeringsbesluit loonbelasting 1965* (BWBR0002489), art. 11: "artikel 33a van de
   Algemene Ouderdomswet". The AOW has no artikel 33a.
5. *Alcoholwet* (BWBR0002458), art. 14: "Titel Va van de Wet op de kansspelen". The link says
   `titeldeel=Va`; the titel is designated `VA`. wetten.overheid.nl resolves `VA` and not
   `Va`, so the link as written is broken.
6. *Omgevingswet* (BWBR0037885), art. 15.37: "artikel 30a, derde lid, van het Wetboek van
   Burgerlijke Rechtsvordering". Rv has no artikel 30a.

### Kept apart, never added to the dangling count

| Class | References | Note |
|---|---:|---|
| Preamble (aanhef, considerans) | {{results_preamble.references}} | {{results_preamble.external_dangling_node}} dangling |
| Amending articles | {{results_quoted_amending_text.references}} | {{results_quoted_amending_text.external_dangling_node}} dangling |
| Editorial notes | {{results_editorial_notes.references}} | not law text |
| EU law (CELEX number) | {{not_checkable_tags.eu_celex}} | {{not_checkable_tags.eu_celex_malformed}} malformed |
| Tag with no target (`doc=""`) | {{not_checkable_tags.untargeted_empty_doc}} | cannot be checked |
| Tag with `doc="onbekend"` | {{not_checkable_tags.untargeted_doc_onbekend}} | cannot be checked |
| Other links | {{not_checkable_tags.other_links}} | not checked |

- **Preamble.** "Gelet op artikel 7.2 van de Wet milieubeheer" states the legal basis as it
  was at enactment, so a later renumbering makes it stale by design. Checked by the kernel in
  separate theorems. A further {{results_preamble.external_target_not_in_force}} point to a
  regeling no longer in force.
- **Amending articles.** These are KOOP's collapsed "Wijzigt het ..." articles, and articles
  whose text is an amendment instruction ("wordt ... vervangen door", "komt te luiden").
  There are {{amending_articles}} such articles. Their references point into the amended law
  as it stood then, so they are checked in separate theorems and not counted against the host.
- **EU law.** CELEX numbers are checked for form only, not against EUR-Lex. Most malformed
  ones have year and number swapped (`32748R2015` for Regulation 2015/848, which is
  `32015R0848`).
- **Untargeted tags.** The words cite something, but the tag does not say what. That is a gap
  in the tagging, not a proven dangling reference.

### Textual citations (a heuristic, not checked)

Citations that are not tagged, in plain words ("artikel 3:40 BW", "artikel 2, derde lid"),
are found by `tools/textual.py`. This is a pattern finder, not a proof, and none of its
numbers are in any total above.

{{textual}}

The tagged, kernel-checked references are the result of this project. The textual layer is a
measured negative result, kept so that the next attempt can start from it. How it works is in
the docstring of `tools/textual.py`.

## How it works

1. **Download.** `tools/fetch.py` asks the official SRU service which version of each
   regeling is in force on {{date}}, then downloads that version's XML: one request per
   second, cached, never fetched twice.
2. **Data.** `tools/generate.py` writes one Lean value per regeling (`NlLaw/D/`): its BWB id,
   type, title, date, and every boek, hoofdstuk, artikel and so on, with its number, its parent
   and whether it is repealed. Leden and onderdelen are kept as short text. **The article text
   is not in Lean.** It is not needed for the checks, and every result links to the text on
   wetten.overheid.nl.
3. **References.** Each tagged reference becomes a Lean value (`NlLaw/C/`) with the target it
   claims and the position where that target should be in the target's data.
4. **Proofs.** For each block of at most 400 references, theorems state the exact list of
   faults, proved by `decide +kernel` using the functions in
   [`NlLaw/Basic.lean`](NlLaw/Basic.lean). The kernel looks up each claimed position and
   compares kind, number and, where needed, the containing parts. One wrong position, or a
   fault list with one entry too many or too few, fails the build.

`lake build` checks all {{lean.theorems}} theorems in {{lean.check_modules}} check modules
over {{lean.data_modules}} data modules. Core Lean 4 only: no Mathlib, no `native_decide`, no
`sorry`, no axioms. CI checks this on every push (`tools/check_lean_source.py`).

The data is stored as a balanced tree, so each lookup takes about log2(n) steps. On 5,000
references, a list lookup took about 29 s of kernel time and 4.0 GB of memory; the tree took
about 11 s and 2.2 GB.

### What counts as a reference

- **Internal or external** is decided by the BWB id in the link, not by the tag name.
- **Target.** If the link names an artikel, the target is the artikel with that number in the
  target regeling. The parts named before it (boek, titel) are only used when the number
  occurs more than once. Without an artikel, the target is the deepest part named, and the
  parts above it must appear among its ancestors. Leden and onderdelen in a link are recorded
  but not checked.
- **Names.** Each part is identified by its own official `jci` designation, the same encoding
  the links use. Underscores become spaces, extra whitespace and one trailing period are
  dropped. Letter case is kept, because wetten.overheid.nl is case-sensitive (example 5).
- **Versions.** Dates in links are ignored on purpose: the question is whether the reference
  resolves in the law as it stands on {{date}}.
- **Repealed articles** stay in the data and are reported in their own class.
- **Treaties.** Some treaties carry only an older `jci` 1.0 designation, which is used when
  there is no 1.3. Treaty annexes (`verdragtekst`) are addressed by links as `bijlage`.
- **Ranges** ("artikelen 4 tot en met 7"): KOOP tags each end separately; each tag is one
  reference.

## Sources and licence

- **Data:** KOOP / Logius, Basiswettenbestand (BWB), dataset
  [basis-wetten-bestand](https://data.overheid.nl/dataset/basis-wetten-bestand),
  published as **CC0 1.0**. The regelingen in force: the SRU service
  `https://zoekservice.overheid.nl/sru/Search`. The XML:
  `https://repository.officiele-overheidspublicaties.nl/bwb/`. All BWB ids with expiry dates
  and abbreviations: `https://zoekservice.overheid.nl/BWBIdService/BWBIdList.xml.zip`.
- **Statuut, Grondwet and treaties** are all in the BWB and included: the Grondwet is
  BWBR0001840, the Statuut voor het Koninkrijk BWBR0002154, and {{bwbv}} treaties (BWBV) in force.
- **Code:** MIT, see [LICENSE](LICENSE). The law and the data derived from it are not covered
  by the MIT licence: under article 11 of the Auteurswet there is no copyright on laws and
  decrees, and the dataset is CC0. Details in [LICENSE](LICENSE).

## Reproduce

Downloading takes at least {{fetch_hours}} hours at one request per second. Generation takes
a few minutes. The last full build took **{{build.wall_clock}}** with
{{build.lean_num_threads}} Lean workers on {{build.machine}}, peaking at
{{build.peak_rss_per_process_mb}} MB per Lean process
([`results/build.json`](results/build.json)). Step by step: [REPRODUCE.md](REPRODUCE.md).

## Limits

- Only tagged references are checked by the kernel. KOOP's tagging is thorough but not
  complete, and plain-text citations are only a heuristic.
- A resolving reference proves that the target exists, not that it is the provision meant.
- Leden and onderdelen in a link are not checked, only artikelen and larger parts.
- External references are checked against the current version of the target. A reference
  written for an older version of a law that was renumbered since shows up as dangling. That
  is the point, but it is not always a drafting error in the citing regeling.
- Only the current version of each regeling. No history.
- The positions and the normalized names are computed by Python, and the kernel proves each
  position right or wrong against the data. A normalization error could hide a real fault only
  if two different designations were mapped to the same name.
- Not checked: {{regelingen_not_checked}}. The government repository answers with a broken
  redirect (HTTP 301 with no target) for it.
- A snapshot of {{date}}. The law changes every week; these results do not.

## Corrections

Changed numbers are listed in [CORRECTIONS.md](CORRECTIONS.md), old and new side by side.

## Related work

- [richardsondx/lean-canadian-law](https://github.com/richardsondx/lean-canadian-law) and
  [lexifina/lean-us-law](https://github.com/lexifina/lean-us-law) do the same for Canadian and
  US law. The method is theirs: law as plain Lean values, faults as data, per-instrument
  `decide` theorems, and each reference carrying the position of its target. This repository
  is independent work from the Dutch official sources.
- [RegelRecht](https://digilab.overheid.nl/projecten/regelrecht/) (Digilab, Dutch government)
  turns law into executable rules. That is complementary: this project checks structure and
  references, not what a rule computes.
- [Moonlit](https://www.moonlit.ai) is a commercial Dutch legal dataset with versions and
  time-in-force. This project uses only the current version.

## Contributing

Found a false positive, or a dangling reference that is real? Please
[open an issue](CONTRIBUTING.md). Starter issues are in [SEED_ISSUES.md](SEED_ISSUES.md), and
plans in [ROADMAP.md](ROADMAP.md).
