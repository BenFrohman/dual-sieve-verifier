#!/usr/bin/env bash
# 30-second offline dry run of GBS Playbook 09 // Sven: Dual-Sieve Verification & Falsification.
# No network, no tokens, nothing published. Writes only into a temporary folder.
set -uo pipefail
cd "$(dirname "$0")/.."
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
GATE="python3 scripts/dual_sieve_gate.py"
STATUS=0

expect() {  # expect <expected-exit> <label> <cmd...>
  local want="$1" label="$2"; shift 2
  "$@" > "$WORK/out.txt" 2>&1
  local got=$?
  if [ "$got" = "$want" ]; then
    echo "  ok   $label (exit $got)"
  else
    echo "  FAIL $label (exit $got, expected $want)"; cat "$WORK/out.txt"; STATUS=1
  fi
}

expect_class() {  # expect_class <case.json> <classification> <exit>
  local case="$1" want="$2" want_exit="$3"
  $GATE classify "$case" --json --output "$WORK/r.json" > /dev/null 2>&1
  local got_exit=$?
  local got
  got="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["classification"])' "$WORK/r.json" 2>/dev/null)"
  if [ "$got" = "$want" ] && [ "$got_exit" = "$want_exit" ]; then
    echo "  ok   $(basename "$case") -> $got (exit $got_exit)"
  else
    echo "  FAIL $(basename "$case") -> $got (exit $got_exit), expected $want (exit $want_exit)"; STATUS=1
  fi
}

echo "== 1. init: write a starter dual-sieve case (Hodge residual class)"
$GATE init "$WORK/case.json"
expect 0 "starter case validates" $GATE validate "$WORK/case.json"
expect 0 "bundled starter case validates" $GATE validate examples/case_starter.json
expect 1 "starter case is RESIDUAL_OPEN (nothing run yet)" $GATE classify "$WORK/case.json"
expect 2 "init refuses to overwrite without --force" $GATE init "$WORK/case.json"

echo
echo "== 2. validate: every bundled example is schema-valid"
for f in examples/case_verified.json examples/case_falsified.json examples/case_residual_open.json \
         examples/case_scaffold_overclaim.json examples/case_sieve_conflict.json; do
  expect 0 "$(basename "$f") validates" $GATE validate "$f"
done

echo
echo "== 3. classify: the five classification outcomes"
expect_class examples/case_verified.json VERIFIED_FORMAL 0
expect_class examples/case_falsified.json FALSIFIED 0
expect_class examples/case_residual_open.json RESIDUAL_OPEN 1
expect_class examples/case_scaffold_overclaim.json RESIDUAL_SCAFFOLD 1
expect_class examples/case_sieve_conflict.json CONTRADICTION_CONFLICT 1

echo
echo "== 4. scaffold-overclaim guard: a Lean skeleton never yields a formal verification"
$GATE classify examples/case_scaffold_overclaim.json --json > "$WORK/scaffold.json"
# classify exits 1 for RESIDUAL_SCAFFOLD, so inspect the saved JSON rather than a pipeline.
if grep -q '"gate": "SCAFFOLD_ONLY"' "$WORK/scaffold.json" \
   && ! grep -q '"classification": "VERIFIED_FORMAL"' "$WORK/scaffold.json"; then
  echo "  ok   formal gate reports SCAFFOLD_ONLY and classification is not VERIFIED_FORMAL"
else
  echo "  FAIL scaffold-overclaim guard"; STATUS=1
fi

echo
echo "== 5. receipts are deterministic and detect tampering"
$GATE classify examples/case_verified.json --json --output "$WORK/r1.json"
$GATE classify examples/case_verified.json --json --output "$WORK/r2.json"
if cmp -s "$WORK/r1.json" "$WORK/r2.json"; then echo "  ok   two runs produce byte-identical reports"; else echo "  FAIL reports differ"; STATUS=1; fi
expect 0 "receipt verifies" $GATE verify-receipt "$WORK/r1.json"
python3 - "$WORK/r1.json" <<'PY'
import json, sys
p = sys.argv[1]
r = json.load(open(p))
r["classification"] = "FALSIFIED"
json.dump(r, open(p, "w"), indent=2, sort_keys=True)
PY
expect 1 "tampered report fails receipt check" $GATE verify-receipt "$WORK/r1.json"

echo
echo "== 6. examples match their generator"
mkdir -p "$WORK/regen"
python3 examples/make_examples.py "$WORK/regen" > /dev/null
for f in case_verified.json case_falsified.json case_residual_open.json case_scaffold_overclaim.json case_sieve_conflict.json; do
  if cmp -s "examples/$f" "$WORK/regen/$f"; then echo "  ok   $f matches generator"; else echo "  FAIL $f differs from generator"; STATUS=1; fi
done

echo
if [ "$STATUS" = 0 ]; then
  echo "Dry run complete: five outcomes classified, scaffold overclaim capped, receipts verified, tampering detected."
else
  echo "Dry run FAILED."
fi
exit "$STATUS"
