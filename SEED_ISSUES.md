# Seed issues

Starter issues to open once the repository is public. Each has a title, labels and a body
that can be pasted as is.

---

## 1. What is Lean, and what is it for here?

**Labels:** `documentation`, `question`, `good first issue`

Several lawyers and non-programmers asked what Lean is and what it adds.

Short answer: Lean is a proof checker, a program that accepts a claim only if every step can be
checked mechanically. Here it checks one kind of claim: "in this regeling, exactly these
references point at nothing". It does not read or interpret the law.

To do: is the explainer in the README ("What is Lean, and why use it for law?") clear to
someone who has never programmed? Suggestions for plainer wording, or a worked example of one
reference from the XML to the Lean theorem, are welcome.

---

## 2. Does a Lean version of the law double the complexity?

**Labels:** `question`, `documentation`

A reply asked whether the old law has to stay next to the Lean version, so that the system
becomes twice as complex.

It does not. Nothing here replaces the law or changes how it is written. This is a read-only
checker that sits beside the official texts: it reads the government's published data and
reports references that point at nothing. The law stays as it is; if this project disappeared
tomorrow, nothing in the legal system would change.

To do: add this as a FAQ entry in the README, and keep the wording of the project consistent
with it ("checker", not "a Lean version of the law").

---

## 3. "The spirit of the law cannot be captured in logic": state the limits

**Labels:** `documentation`

Agreed, and this project does not try. It checks whether references point at something that
exists. It does not check whether they point at what was meant, and it says nothing about
meaning, purpose or fairness. Interpretation stays with people.

To do: review the "What the check proves" and "What it does not prove" sections of the README.
Is anything there overstated? Is a limit missing?

---

## 4. Missing regeling BWBR0015091

**Labels:** `data`, `bug`

BWBR0015091 ("Inhaalverbod voor vrachtauto's op diverse autosnelwegen in beheer bij het Rijk",
a ministeriële regeling) is in force according to the SRU service, but the repository answers
its XML URL with HTTP 301 and no `Location` header, so it cannot be downloaded. It is the only
one of 22,378 missing, and it is listed in `results/counts.json` under
`regelingen_not_checked`.

No other regeling has a tagged reference to it, so its absence changes no other result; only
its own outgoing references are unchecked.

To do: retry later; if it persists, report it to KOOP.

---

## 5. Textual citations: precision is 8% to 15%, help improve the heuristic

**Labels:** `help wanted`, `heuristic`

Untagged citations in plain words are found by `tools/textual.py`. Of 40 hand-judged
candidates, 3 were real and 3 uncertain (`results/textual-precision-sample.csv`). Most false
positives cite another law (an EU regulation, a treaty, a law named earlier in the sentence)
that the pattern finder cannot tell apart from the regeling it is in.

To do: better recognition of what a citation refers to ("van die wet", "van de richtlijn",
treaty articles), and a larger judged sample. The textual layer must stay separate from the
kernel-checked results.

---

## 6. References to repealed articles: how to classify them?

**Labels:** `question`, `classification`

In the law text, 1,635 internal and 5,599 external references point at an artikel that still
exists in the data but is marked `vervallen` (repealed). They resolve, so they are not counted
as dangling, and they are reported in their own class.

Some are probably fine (a transitional rule that refers to the old article on purpose); some
are probably stale (the legislator forgot to update the reference). To do: propose a way to
tell them apart, or a sample judged by hand.

---

## 7. Call for reviewers: check flagged dangling references against the official text

**Labels:** `help wanted`, `good first issue`, `review`

`results/dangling-refs.md` lists 1,079 dangling references in the law text. Six were checked by
hand (README, "Checked by hand"). The rest have not been.

How to help: pick a few rows, open the link, and check whether the target exists on
wetten.overheid.nl. Report what you find with the **Finding** issue template, whether it is a
real error in the law or a mistake in this project. Please say which rows you checked so work is
not duplicated.

---

## 8. Version history

**Labels:** `enhancement`

v1 uses only the toestand of each regeling in force on 2026-12-09. Many "dangling" references
were correct when written and broke when the target was renumbered later. Checking each
reference against the version in force at the time needs the full history, which the BWB
offers (all toestanden, via the bulk set or per-toestand downloads).

Related work: [Moonlit](https://www.moonlit.ai) is a commercial Dutch legal dataset with
versions and time-in-force.

---

## 9. Reproducibility: pin the snapshot date and publish checksums

**Labels:** `enhancement`, `reproducibility`

The snapshot date is a constant (`DATE` in `tools/generate.py`, and `--date` for the fetcher).
To do: keep it in one place, and publish SHA-256 checksums of the inputs (SRU pages,
BWBIdList, every XML file) and the outputs (`results/`), so anyone can confirm that a rerun
gives the same results.

---

## 10. Host the raw XML so contributors can skip the 6.5-hour download (later)

**Labels:** `enhancement`, `infrastructure`

A TODO for later; nothing is set up yet. A full download is about 22,400 requests at one per
second. The gzipped XML cache is about 250 MB of files (364 MB on disk). Putting it in an
object store (for example a Cloudflare R2 bucket), with a checksum list, would let contributors
start from `tools/generate.py parse` without the crawl and without loading the government
servers. The data is CC0, so redistribution is allowed.
