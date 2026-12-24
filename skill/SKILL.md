---
name: dual-sieve-verification
description: GBS Playbook 09 // Sven. Classify a candidate claim or class with a constructive verification sieve (Sieve A), an obstruction/falsification sieve (Sieve B), and a residual-open bucket, while a formal-status gate keeps Lean skeletons and unproved developments from being reported as formal proofs. Uses scripts/dual_sieve_gate.py.
license: MIT
---

# Dual-Sieve Verification & Falsification (GBS Playbook 09 // Sven)

Use this skill when a task asks whether a candidate claim, class, or hypothesis is verified, falsified, or still open; when a result leans on a Lean development whose status is unclear; or when a report risks calling a witness, a passing build, or a skeleton a "formal proof".

It generalizes the operational dual-sieve architecture in `BenFrohman/Hodge-Dual-Sieve` (*A Dual-Sieve Operational Architecture for Hodge Class Verification and Falsification*, Benjamin Stanley Frohman): constructive certificates act as sufficient conditions on the positive side, and obstruction or counterexample search is concentrated on the irreducible remainder that no certificate accepts. The same split works for any rigorous claim-classification workflow: code-correctness claims, benchmark results, security audits, replication studies, and research hypotheses.

## The two sieves

**Sieve A: constructive / verification sieve.** Checks that, if passed with an explicit recorded witness, are sufficient for the claim.
- Hodge source: Certificate I (locality pruning), Certificate II (finite-order return), Certificate III (coarse-graining projection, stated for `K3^[2]`-type hyperkähler fourfolds). A class that passes at least one certificate is archived with its explicit cycle witness (`pass_rule: "any"`).
- Generic: a constructive proof object, an explicit counterexample-free construction, a reproduced computation with recorded inputs and outputs, or a checked derivation.
- A check marked `pass` without a recorded witness does **not** count.

**Sieve B: falsification / obstruction sieve.** Checks that look for an obstruction, counterexample, or invariant violation.
- Hodge source: non-constructive obstruction arguments restricted to the irreducible remainder `F(X)`, the residual classes accepted by none of Certificates I–III.
- Only an obstruction marked `obstruction_found` **and** `verified: true` falsifies. An unverified obstruction keeps the case open.

**Residual.** If neither sieve closes the case, it is `RESIDUAL_OPEN`. Report the next probes; never round an open case up to verified or down to falsified.

## Formal-status gate (Lean / Truth Gate honesty lock)

Record `formal.lean_status` and the gate inputs honestly:

| `lean_status` | Meaning | Formal gate |
| --- | --- | --- |
| `skeleton` | Placeholder definitions (for example `HodgeDualSieve.lean`: `ResidualClass := Unit`, predicates defined as `True`, one elementary theorem) | `SCAFFOLD_ONLY` |
| `unproved` | Real development, but not completed or not kernel-checked | `UNPROVED` |
| `kernel_checked` | Claims a kernel-checked build | `FORMAL_OK` only if **all** hold: `semantics_lock`, `correspondence_verified`, `axiom_audit_passed`, `sorry_free`, and recorded `build_evidence`; otherwise `UNPROVED` |
| `none` | No formal development attached | `NOT_FORMALIZED` |

Rules:
- `HodgeDualSieve.lean` is currently a placeholder skeleton with no `Semantics.lean` / Truth Gate lock. Treat it as `skeleton` / `SCAFFOLD_ONLY`. A green build, a sorry-free scan, or a standard-axiom audit of a skeleton shows the skeleton compiles cleanly; it does not formalize the certificates or the soundness argument.
- Never emit `VERIFIED_FORMAL` unless the formal gate is `FORMAL_OK`.
- Never hand-type `#print axioms` output; use the audit output produced by CI.
- A narrower result is never restated as a stronger one.
- Route Lean builds, axiom audits, and CI to the build/CI owner. Never publish, and never call a publication API, from this skill.

## Decision matrix

| Sieve A | Sieve B | Formal gate / claim | Classification |
| --- | --- | --- | --- |
| pass | no verified obstruction | `FORMAL_OK` | `VERIFIED_FORMAL` |
| pass | no verified obstruction | `NOT_FORMALIZED` | `VERIFIED_AUDIT` |
| pass | no verified obstruction | `SCAFFOLD_ONLY` or `UNPROVED`, no formal claim | `EMPIRICAL_WITNESS_ONLY` (warning) |
| pass | no verified obstruction | claims `formally_verified`/`proved` while gate is not `FORMAL_OK` | `RESIDUAL_SCAFFOLD` (overclaim finding) |
| not pass | verified obstruction | any | `FALSIFIED` |
| pass | verified obstruction | any | `CONTRADICTION_CONFLICT` (no verdict until resolved) |
| not pass | no verified obstruction | any | `RESIDUAL_OPEN` (next probes) |

## Procedure

1. Write or collect a case manifest: `python3 scripts/dual_sieve_gate.py init case.json`, then fill in the candidate statement, Sieve A checks (status, witness, evidence), Sieve B checks (status, verified, evidence), and the formal ledger.
2. Validate: `python3 scripts/dual_sieve_gate.py validate case.json`. Fix schema errors before classifying.
3. Classify: `python3 scripts/dual_sieve_gate.py classify case.json --json --output report.json`.
4. Read the classification, findings, warnings, and next probes. State the result at exactly the level the classification supports.
5. Keep the receipt: `python3 scripts/dual_sieve_gate.py verify-receipt report.json`. The SHA-256 receipt covers the canonical report with no timestamps or paths, so anyone can recompute it.

## Reporting discipline

- `VERIFIED_FORMAL`: say "formally verified", and cite the kernel build evidence and correspondence.
- `VERIFIED_AUDIT` / `EMPIRICAL_WITNESS_ONLY`: say "verified by recorded witness/audit", and say plainly that no formal proof is attached.
- `RESIDUAL_SCAFFOLD`: say the witness is recorded but the formal claim is not supported; name the missing gate inputs.
- `FALSIFIED`: name the verified obstruction and its evidence.
- `CONTRADICTION_CONFLICT`: report the conflict; do not pick a side without re-checking both records.
- `RESIDUAL_OPEN`: say "open", and list the next probes.
- Cite the source work and its provenance. Do not add or remove scope banners the author did not ask for.

## Provenance note

Upstream `BenFrohman/Hodge-Dual-Sieve` licenses code under Apache-2.0 and the preprint under CC BY 4.0 (see its `NOTICE`). This playbook's own code and skill are MIT, Copyright (c) 2026 Benjamin Stanley Frohman.
