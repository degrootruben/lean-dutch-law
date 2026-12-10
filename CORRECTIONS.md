# Corrections

Every change to a published number is listed here, old and new side by side, with the reason.
The numbers themselves come from [`results/counts.json`](results/counts.json).

## Before first publication

Nothing has been published yet. These are the fixes made while building the first version, so
that the history of the method is visible.

### 2026-12-10: textual citations, `ok` and `ok_repealed_target`

- Old: 13,850 and 313. New: 13,849 and 314.
- Why: same-length law titles were tie-broken in an order that depended on Python's hash seed.
  They are now sorted, so runs are deterministic. One citation moved class. The 1,328
  unverified candidates did not change.

### 2026-12-10: heading of `results/dangling-refs.md`

- Old: "In the enacted text: 33625".
- New: "Headline: 1,079 dangling" (31 internal + 1,048 external), with the 30,368 references to
  regelingen no longer in force and the 2,178 malformed CELEX numbers in their own sub-sections.
- Why: the old heading counted every row in the section, which read as 33,625 dangling
  references. `counts.json` was right all along.

### Pilot: textual citations

- Old: reported as faults. New: reported as "unverified candidates".
- Why: in a hand-judged sample of 40, 3 were real and 3 uncertain (precision 8% to 15%).

### Pilot: the dangling headline

- Old: included references to regelingen no longer in force.
- New: excludes them; they are reported separately (30,368 in the law text).
- Why: those targets exist, they are just no longer in force, and most such citations are
  deliberate (transitional law).

### Pilot: preamble and amending articles

- Old: counted as law text. New: their own classes.
- Why: a preamble states the legal basis at enactment, and an amending article points into the
  law it amends. Neither is a fault of the citing regeling.

### Pilot: treaty annexes (MARPOL)

- Old: false faults. New: none.
- Why: some treaties carry only a `jci` 1.0 designation, and their annexes are `verdragtekst`
  elements that links address as `bijlage`. Both are now handled.

### Pilot: false internal faults

- Old: 10 in a 388-regeling sample, all false. New: 0.
- Why: links write spaces as `_` (`76a_ter`), and some headings carry a different label than
  their element (a `paragraaf` headed "Onderafdeling 1"). Each part is now identified by its own
  official `jci` designation.
