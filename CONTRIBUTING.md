# Contributing

Thanks for looking. The most useful help needs no programming: checking results against the
official text.

## Report a finding

Use the **Finding** issue template. It asks for:

- the regeling (BWB id, for example `BWBR0002008`) and the artikel the reference is in;
- the reference text, as it appears in the law;
- the link (from `results/dangling-refs.md` or wetten.overheid.nl);
- why you think it is a real error in the law, or a mistake in this project's parser.

Both kinds are welcome. A false positive (a "dangling" reference that does resolve) is a bug
here and will be fixed and listed in [CORRECTIONS.md](CORRECTIONS.md).

To check a reference yourself: open its link on wetten.overheid.nl. If the target exists, the
site jumps to it. If the site shows the front page of the regeling instead, it cannot find the
target either.

## Change the code

- Python 3.12, standard library only. Lean 4 core only (no Mathlib), toolchain pinned in
  `lean-toolchain`.
- Never edit generated files by hand: `NlLaw/D/`, `NlLaw/C/`, `NlLaw/Index.lean`,
  `NlLaw.lean`, `results/` and `README.md`. Change `tools/` (and `tools/README.template.md`
  for the README), then regenerate as in [REPRODUCE.md](REPRODUCE.md).
- Every decision about what counts as a reference is in `tools/generate.py`. If you change one,
  say in the pull request how the numbers in `results/counts.json` move, and add a row to
  [CORRECTIONS.md](CORRECTIONS.md).
- Before opening a pull request:

  ```sh
  python3 -I tools/check_lean_source.py   # no sorry / native_decide / axioms
  python3 -I tools/check_counts.py        # counts.json agrees with the CSVs
  python3 -I tools/smoke_modules.py | xargs lake build   # five key laws, about 8 minutes
  ```

  CI runs the same. The full build (`sh tools/build.sh`, about 2 hours) can be started by hand from the
  Actions tab ("Full build").

## Ground rules

- Be polite to the government servers: `tools/fetch.py` sends at most one request per second
  and backs off on errors. Keep it that way.
- This is not legal advice and not an official version of the law. Keep wording neutral: a
  dangling reference is a fact about the data, not a judgement about the legislator.
