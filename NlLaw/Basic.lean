/-!
# NlLaw.Basic: core types for Dutch national law (BWB) as Lean data

Hand-written. Everything under `NlLaw/D`, `NlLaw/C` and `NlLaw/Index.lean` is generated
by `tools/generate.py` from the official BWB XML and imports only this file.

The law is plain data. Faults are data. Each check is a Boolean function, and each
generated check module proves, with `decide +kernel`, that the check returns exactly the
stated fault list. Core Lean only: no Mathlib, no `native_decide`, no axioms.

## Why positions and a tree

Each reference carries the position of the node it claims to point at. The kernel looks
the position up and compares kinds and numbers; it never searches. This is the "position"
form from `lean-canadian-law` (a list scan ran out of memory there). Here the positions
index a balanced binary tree rather than a list, so a lookup costs about log2(n) steps
instead of n: a heap code `c` is read from its lowest bit upward, `1` is the root, an even
bit goes left, an odd bit goes right. Code `0` (or any code that misses at `pos`) falls back to
a full tree walk (`findHit`), so every reference in a proved node-fault list is verified
by the kernel to match no node anywhere in the regeling tree, while resolving lookups stay
logarithmic.
-/

namespace NlLaw

/-- A binary tree; the regelingen's nodes are stored in document order (in-order). -/
inductive T (α : Type) where
  | leaf : T α
  | node : T α → α → T α → T α

/-- Look up heap code `c` (root = 1; lowest bit first: 0 = left, 1 = right). -/
def T.at {α : Type} : T α → Nat → Option α
  | .leaf, _ => none
  | .node l x r, c =>
    if c == 0 then none
    else if c == 1 then some x
    else if c % 2 == 0 then T.at l (c / 2) else T.at r (c / 2)

/-- One structural element of a regelingen: boek, deel, titeldeel, hoofdstuk, afdeling,
    paragraaf, artikel, bijlage, ... (the XML element name).
    - `nr`: its number as printed in the heading (`"3:40"`, `"1a"`, `"IV"`), `""` if none.
    - `parent`: heap code of the enclosing structural element, `0` = the regelingen itself.
    - `live`: `false` when the element has status `vervallen` (a repealed placeholder).
    - `subs`: its leden and onderdelen as compact text, space-separated, for example
      `"1 2 2.a 2.b 3"`. Article text is not stored in Lean; it stays in the XML cache. -/
structure Node where
  kind : String
  nr : String
  parent : Nat
  live : Bool
  subs : String

/-- One regelingen (current toestand). -/
structure Reg where
  id : String
  soort : String
  citeertitel : String
  toestand : String
  nodes : T Node

/-- Stand-in target for a reference to a BWB id that is not in force today. -/
def Reg.absent : Reg := ⟨"", "", "", "", .leaf⟩

/-- Does the ancestor chain starting at heap code `c` contain the containers `w`
    (nearest first) as a subsequence? `fuel` bounds the walk (nesting depth). -/
def within (t : T Node) : Nat → List (String × String) → Nat → Bool
  | _, [], _ => true
  | 0, _ :: _, _ => false
  | fuel + 1, (k, n) :: w, c =>
    match t.at c with
    | none => false
    | some x =>
      if x.kind == k && x.nr == n then within t fuel w x.parent
      else within t fuel ((k, n) :: w) x.parent

/-- Walk `sub` to check whether any node in `root` has this kind and number inside `w`.
    Called only when the O(log n) lookup at `pos` returns `none`, so every claimed
    dangling node fault is kernel-verified absent across the whole tree. -/
def findHit (root : T Node) (kind nr : String) (w : List (String × String)) : T Node → Option Node
  | .leaf => none
  | .node l x r =>
    if x.kind == kind && x.nr == nr && within root 32 w x.parent then some x
    else match findHit root kind nr w l with
      | some y => some y
      | none => findHit root kind nr w r

/-- Does the node at `pos` in `t` have this kind and number, inside these containers?
    Falls back to `findHit` when `t.at pos` is `none` (including `pos = 0`). -/
def hits (t : T Node) (kind nr : String) (w : List (String × String)) (pos : Nat) : Option Node :=
  match t.at pos with
  | none => findHit t kind nr w t
  | some x => if x.kind == kind && x.nr == nr && within t 32 w x.parent then some x else none

/-- A tagged reference to the host regelingen itself (`intref`/`extref` whose BWB id is
    the host's). `site` is the citing element (`"artikel 5"`); the target is the node of
    kind `kind` and number `nr` (from the `jci` link), inside containers `w`, claimed to
    be at heap code `pos`. -/
structure IRef where
  site : String
  kind : String
  nr : String
  w : List (String × String)
  pos : Nat

/-- Internal references that resolve to no node of the host. -/
def intFaults (r : Reg) : List IRef → List (String × String × String)
  | [] => []
  | q :: qs =>
    match hits r.nodes q.kind q.nr q.w q.pos with
    | some _ => intFaults r qs
    | none => (q.site, q.kind, q.nr) :: intFaults r qs

/-- Internal references that resolve, but to a repealed (`vervallen`) placeholder. -/
def intRepealed (r : Reg) : List IRef → List (String × String × String)
  | [] => []
  | q :: qs =>
    match hits r.nodes q.kind q.nr q.w q.pos with
    | some x => if x.live then intRepealed r qs else (q.site, q.kind, q.nr) :: intRepealed r qs
    | none => intRepealed r qs

/-- A tagged reference to another regelingen. `bwb` is the target BWB id from the tag,
    `ipos` its claimed heap code in the index of regelingen in force, `tgt` the target's
    data (`Reg.absent` if it is not in force), and, when the link names a node, its kind,
    number, containers and claimed heap code in the target. `kind = ""` means the link
    names the whole regelingen. -/
structure ERef where
  site : String
  bwb : String
  ipos : Nat
  tgt : Reg
  kind : String
  nr : String
  w : List (String × String)
  pos : Nat

/-- Is `q.bwb` at its claimed place in the index, and is `q.tgt` that regelingen? -/
def regOk (index : T String) (q : ERef) : Bool :=
  match index.at q.ipos with
  | some b => b == q.bwb && q.tgt.id == q.bwb
  | none => false

/-- External references whose target regelingen is not in force today. -/
def extRegFaults (index : T String) : List ERef → List (String × String)
  | [] => []
  | q :: qs => if regOk index q then extRegFaults index qs else (q.site, q.bwb) :: extRegFaults index qs

/-- External references whose target regelingen is in force, but that name a node
    (artikel, hoofdstuk, ...) the target does not have. -/
def extNodeFaults (index : T String) : List ERef → List (String × String × String × String)
  | [] => []
  | q :: qs =>
    if regOk index q && q.kind != "" then
      match hits q.tgt.nodes q.kind q.nr q.w q.pos with
      | some _ => extNodeFaults index qs
      | none => (q.site, q.bwb, q.kind, q.nr) :: extNodeFaults index qs
    else extNodeFaults index qs

/-- External references that resolve, but to a repealed placeholder in the target. -/
def extRepealed (index : T String) : List ERef → List (String × String × String × String)
  | [] => []
  | q :: qs =>
    if regOk index q && q.kind != "" then
      match hits q.tgt.nodes q.kind q.nr q.w q.pos with
      | some x => if x.live then extRepealed index qs else (q.site, q.bwb, q.kind, q.nr) :: extRepealed index qs
      | none => extRepealed index qs
    else extRepealed index qs

end NlLaw
