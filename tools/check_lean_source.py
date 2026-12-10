#!/usr/bin/env python3
"""Check that no Lean file weakens the proofs.

  python3 -I tools/check_lean_source.py

Strips comments and string literals (law titles contain words like "extern"), then fails on
any of: sorry, admit, native_decide, axiom, implemented_by, extern, unsafe, opaque,
partial, or on a theorem in NlLaw/C that is not proved `by decide +kernel`.
"""
import glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN = re.compile(r"(?<![\w.'])(sorry|admit|native_decide|axiom|implemented_by|extern|unsafe|opaque|partial)(?![\w'])")


def code_only(src):
    """Lean source with comments and string literals blanked (line breaks kept)."""
    out, i, n, depth = [], 0, len(src), 0
    while i < n:
        if depth:
            if src.startswith("/-", i):
                depth += 1; i += 2
            elif src.startswith("-/", i):
                depth -= 1; i += 2
            else:
                out.append("\n" if src[i] == "\n" else " "); i += 1
        elif src.startswith("/-", i):
            depth = 1; i += 2
        elif src.startswith("--", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src[i] == '"':
            i += 1
            while i < n and src[i] != '"':
                i += 2 if src[i] == "\\" else 1
            i += 1
            out.append('""')
        else:
            out.append(src[i]); i += 1
    return "".join(out)


files = sorted(glob.glob(os.path.join(ROOT, "NlLaw", "**", "*.lean"), recursive=True)) + [os.path.join(ROOT, "NlLaw.lean")]
bad, theorems = [], 0
for p in files:
    code = code_only(open(p, encoding="utf-8").read())
    rel = os.path.relpath(p, ROOT)
    for ln, line in enumerate(code.split("\n"), 1):
        m = FORBIDDEN.search(line)
        if m:
            bad.append(f"{rel}:{ln}: `{m.group(1)}`")
    if os.sep + "C" + os.sep in p:
        # the generator writes each theorem on one line
        for ln, line in enumerate(code.split("\n"), 1):
            if line.startswith("theorem"):
                theorems += 1
                if not line.rstrip().endswith(":= by decide +kernel"):
                    bad.append(f"{rel}:{ln}: theorem not proved `by decide +kernel` on its own line")
if bad:
    print("\n".join(bad[:50]))
    print(f"{len(bad)} problem(s)")
    sys.exit(1)
print(f"ok: {len(files)} Lean files, {theorems:,} theorems, all `by decide +kernel`; "
      "no sorry/admit/native_decide/axiom/implemented_by/extern/unsafe/opaque/partial")
