#!/usr/bin/env bash
# tests/test_lab_card.sh — EXPERIMENT CARDS (C1): the card file format, `lab card new/check/show`,
# `lab claim link-card`, and the "no card, no holds" gate on confirm + aim-log (results only; other
# kinds exempt). Runs lab-know against a throwaway LAB_HOME; exits non-zero on failure.
#   Run: bash tests/test_lab_card.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KNOW="$HERE/bin/lab-know"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export LAB_HOME="$T" LAB_FROM="test"
K(){ python3 "$KNOW" "$@"; }
fail(){ echo "FAIL: $*"; exit 1; }
ok(){ echo "  ok: $*"; }

# experiment dir with a real script + real output file (card floor requires both to exist on disk)
E="$T/exp"; mkdir -p "$E/scripts"
printf 'print("hi")\n' > "$E/scripts/run.py"
printf 'metric\tvalue\nauroc\t0.83\n' > "$E/results.tsv"

# --- scaffold + validate -----------------------------------------------------
K add --statement "model-a beats baseline on fixture A" --kind result --status open \
  --setting "Simulated benchmark, N=20, fixture A" --id CL1 >/dev/null
K card new "$E" --claim CL1 >/dev/null
[ -f "$E/CARD.md" ] || fail "card new must scaffold CARD.md"
grep -q "CL1" "$E/CARD.md"        || fail "scaffold must prefill claims: header"
grep -q "N=20" "$E/CARD.md"  || fail "scaffold must prefill Setup from the claim's setting"
ok "card new scaffolds + prefills from the claim"

K card check "$E/CARD.md" >/dev/null 2>&1 && fail "an unfilled STUB must FAIL check (empty sections)"
ok "check rejects the unfilled stub"

cat > "$E/CARD.md" <<EOF
# CARD: model-a vs baseline on fixture A
claims: CL1    aim:     author: test    date: 2026-08-19

## Question
Does model-a beat the baseline on fixture A?

## Setup
Simulated benchmark, N=20, features from fixture A.

## Implementation
Ran scripts/run.py under conda env model-a (numpy 1.23).

## Outcome
AUROC 0.83, logged in results.tsv.

## Limitations
Only one synthetic fixture was tested.

## Repro
python scripts/run.py --out results.tsv
EOF
K card check "$E/CARD.md" >/dev/null || fail "a filled card with real script+output paths must PASS"
ok "check passes a filled card (real script + output paths exist)"

# a card whose paths DON'T exist must fail even if sections are full
cat > "$E/BADPATHS.md" <<EOF
# CARD: broken pointers
claims: CL1    aim:
## Setup
real content here for setup
## Implementation
ran nonexistent/ghost.py somewhere
## Outcome
see nonexistent/ghost_out.tsv
## Limitations
none stated but text present
EOF
K card check "$E/BADPATHS.md" >/dev/null 2>&1 && fail "paths that don't stat must FAIL the floor"
ok "check rejects non-existent script/output paths"

# --- the gate: no card, no holds (results only) ------------------------------
K confirm CL1 --status holds >/dev/null 2>&1 && fail "result->holds without a card must be BLOCKED"
K show CL1 | head -1 | grep -q '^\[OPEN\]' \
  || fail "a blocked confirm must NOT mutate the claim (must stay open)"
ok "gate blocks result->holds without a card, and leaves the claim open"

K confirm CL1 --status holds --card "$E/CARD.md" >/dev/null || fail "confirm --card (valid) must succeed"
K show CL1 | grep -q "card *:.*CARD.md" || fail "confirm --card must store the pointer"
ok "confirm --card promotes to holds + records the pointer"

K card show CL1 | grep -q "model-a vs baseline" || fail "card show must render the linked file"
ok "card show resolves the pointer and prints the card"

# waiver path
K add --statement "trivial derived ratio" --kind result --status open --setting "arith on CL1" --id CL2 >/dev/null
K confirm CL2 --status holds --no-card "trivial arithmetic, card overkill" >/dev/null \
  || fail "confirm --no-card must succeed"
K show CL2 | grep -qi "waiv" || fail "waiver reason must be recorded + shown"
ok "confirm --no-card records an audited waiver"

# link-card onto an already-holds claim (backfill), clearing the waiver
K add --statement "same-card second claim" --kind result --status open --setting "same fixture A run" --id CL3 >/dev/null
K confirm CL3 --status holds --no-card "backfill later" >/dev/null
K link-card CL3 "$E/CARD.md" >/dev/null || fail "link-card must attach a valid card"
K show CL3 | grep -q "card *:.*CARD.md" || fail "link-card must set the pointer (and clear the waiver)"
ok "link-card backfills a card onto an existing holds claim"

# link-card rejects an invalid card
K link-card CL3 "$E/BADPATHS.md" >/dev/null 2>&1 && fail "link-card must reject a card failing the floor"
ok "link-card runs check first (rejects an invalid card)"

# --- exemptions --------------------------------------------------------------
K add --statement "an insight, not a result" --kind insight --status open --setting "meta" --id CL4 >/dev/null
K confirm CL4 --status holds >/dev/null 2>&1 || fail "non-result (insight) -> holds must be EXEMPT from the gate"
ok "insight/lesson/decision/fact are exempt (no card required)"

# aim-log gate mirrors confirm
A(){ python3 "$KNOW" aim "$@"; }
mkdir -p "$T/decisions"
printf '%s\n' '# Aim 1: root' '## Aim 1.1: child' '### Aim 1.1.2: leaf' > "$T/decisions/aims.md"
A seed --commit >/dev/null
A log 1.1.2 --result "logged holds result" --setting "s" --status holds >/dev/null 2>&1 \
  && fail "aim log --status holds without a card must be BLOCKED"
A log 1.1.2 --result "logged holds result" --setting "s" --status holds --no-card "fixture" >/dev/null \
  || fail "aim log --status holds --no-card must succeed"
ok "aim log honors the same 'no card, no holds' gate"

# --- C2: `lab claim review --no-card` backfill queue ---------------------------
# state so far: CL1 has a card, CL2 has a waiver, CL3 has a card (via link-card).
# add a holds result with NEITHER -> it must be the ONLY one listed.
K add --statement "holds result needing a card" --kind result --status open --setting "s" --id BF1 >/dev/null
K confirm BF1 --status holds --no-card "temp" >/dev/null
# strip the waiver so BF1 has neither card nor waiver (simulate a legacy holds)
python3 -c "import sqlite3;sqlite3.connect('$T/knowledge.db').execute(\"UPDATE claim SET card_waiver=NULL WHERE id='BF1'\").connection.commit()" 2>/dev/null \
  || python3 - "$T/knowledge.db" <<'PY'
import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE claim SET card_waiver=NULL WHERE id='BF1'"); c.commit()
PY
out="$(K review --no-card)"
echo "$out" | grep -q "BF1" || fail "review --no-card must list the holds result lacking card+waiver"
echo "$out" | grep -q "CL1" && fail "review --no-card must NOT list a claim that has a card"
echo "$out" | grep -q "CL2" && fail "review --no-card must NOT list a claim with a recorded waiver"
ok "review --no-card lists only holds results missing BOTH card and waiver"

# --- C2: maint card pointer-audit (stat only) ---------------------------------
# CL1 has a valid card; break it by removing the file, then maint must flag it BROKEN.
mv "$E/CARD.md" "$E/CARD.moved"
audit="$(K maint 2>&1)"
echo "$audit" | grep -qi "card audit" || fail "maint must run a card audit"
echo "$audit" | grep -qi "BROKEN" || fail "maint must flag the broken CL1 pointer"
echo "$audit" | grep -q "CL1" || fail "maint audit must name the broken claim"
mv "$E/CARD.moved" "$E/CARD.md"    # restore so a re-run is clean
ok "maint audits card pointers and flags broken ones (stat only)"

# --- confirm on an already-decided claim must NAME the escape route (link-card) ------------------
# (model-a read the bare "confirm is for open claims" error as "no path exists" and reported a
#  gap that did not exist; the fix is that the failure names the verb that DOES work.)
K add --statement "triaged before cards existed" --kind result --status open --setting s --id PRE1 >/dev/null
python3 - "$T/knowledge.db" <<'PY'
import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE claim SET status='holds' WHERE id='PRE1'"); c.commit()
PY
out="$(K confirm PRE1 --status holds --card "$E/CARD.md" 2>&1 || true)"
echo "$out" | grep -q "link-card PRE1" || fail "confirm-on-decided must point at 'lab claim link-card <id>'"
ok "confirm on an already-decided claim names link-card as the way out"
K link-card PRE1 "$E/CARD.md" >/dev/null || fail "link-card must still attach to a decided claim"
ok "link-card attaches to a pre-card-era holds claim"

# --- card check must RESOLVE the claims:/aim: header, not trust it -------------------------------
# (morpheus's card carried a hand-typed claim id that no claim ever had; nothing caught it.)
cat > "$E/GHOST.md" <<'CARDEOF'
# CARD: ghost header
claims: NO-SUCH-CLAIM-ID    aim: 99.99
## Setup
real setup content here
## Implementation
ran scripts/run.py under env foo
## Outcome
numbers live in results.tsv
## Limitations
single dataset, no control
CARDEOF
gout="$(K card check "$E/GHOST.md" 2>&1 || true)"
echo "$gout" | grep -q "NO-SUCH-CLAIM-ID" || fail "check must flag a claims: id that resolves to nothing"
echo "$gout" | grep -q "99.99"            || fail "check must flag an aim: id that resolves to nothing"
echo "$gout" | grep -q "passes the card floor" || fail "an unresolvable header WARNS, never blocks (a card may precede its claim)"
ok "card check resolves claims:/aim: header ids (warns, does not block)"

echo "ALL CARD TESTS PASSED"
