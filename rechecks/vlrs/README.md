# A dated recheck of the 1,079 dangling references

For each of the 1,079 dangling references in `results/dangling-refs.csv.gz` (`ctx=law`, `status=dangling`, commit `dd815581`), this folder says when the target stopped being in the law, if ever, and whether the reference was already broken when its source text took effect. It changes no file of this repository.

`recheck.csv` has one row per reference, keyed like the list: `host`, `site`, `text`, `doc` and `occurrence` (0 for the first row with that key, 1 for the second, and so on). The rows join one to one. Results follow VLRS [0.1.0-beta.1] (`standard`), a draft standard for dated, checkable references in law (https://vlrs.org).

| Result | Rows | Meaning |
|---|---:|---|
| `resolved_at_other_date`, `ended_after_source` | 499 | The target was in force when the source took its text and ended later |
| `resolved_at_other_date`, `ended_on_source_date` | 68 | The target ended on the day the source took its text |
| `resolved_at_other_date`, `ended_before_source` | 168 | The target had ended before the source took its text |
| `resolved_at_other_date`, `ended_before_coverage` | 61 | The register keeps a 'vervallen' marker with the day it ended |
| `dangling` | 137 | No version since 2002 prints or marks the target |
| `undetermined` | 98 | Can't be decided, mostly because the source predates 2002 (91) |
| `not_cited` | 48 | Every reader found the tag's words cite another unit |

So 499 references worked when they were written and broke later, and 236 were broken on the day the source took its text.

## Checking a row again

Each row names the source version (`source_rendition`, a BWB label such as `2002-01-01_0`), the SHA-256 of that document as fetched (`source_fingerprint`), the day the source text took effect (`source_in_force_from`), the last version that printed the target (`target_last_rendition`), the day the target ended (`target_ended_on`), and the act that ended it (`broken_by`). `broken_by_basis` is `stated` where the register names the act (283) and `inferred` where it's a candidate from commencement on that day (505). Every row is read as of 2026-12-09 and as the register stood on 2026-12-09 (`as_of`, `as_known_on`). Open the version on wetten.overheid.nl, or fetch it from the BWB repository and compare the hash. The full run, with caveats and spans per row, is at https://vlrs.org/runs/nl.

`tag_number_in_words` is a mechanical check: is the target's number in the tag's words? `words_check` is filled in only where every reader found that the words cite another unit, and `words_check_by` names them.

## How it was checked

Two AI models, Grok 4.7 and Claude Opus 5.5, each read the words of all 1,079 tags alone, without seeing any result. They agree on 989 rows. A row is `not_cited` only where every reading says no. Each model also judged the same 150 sampled results, 25 from each result above but `not_cited`, against wetten.overheid.nl, again alone:

| Reader | Right | Wrong | Unsure |
|---|---:|---:|---:|
| Claude Opus 5.5 | 136 | 11 | 3 |
| Grok 4.7 | 130 | 10 | 10 |

They call 7 of the same rows wrong, and 14 in all. The full run names them and their causes.

## Limits

- AI models did every reading, and no person checked them. Nothing here is proved: every result is a program's reading of the register, and every words check is a reading.
- Versions are held from 2002 at the earliest, so nothing is known about a target before then.
- Open questions: treaty parts printed under another heading (ANNEX 1C for bijlage 1C), one chapter printed as another element, and one annex that differs only in letter case. Those rows stay `dangling` until a rule settles them.
- The 48 tags whose words cite another unit are errors in the register's own tags. This repository copied them faithfully.
- The consolidated text is not the authentic publication of the law.
