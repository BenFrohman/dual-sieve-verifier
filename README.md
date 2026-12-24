# Dual-Sieve Verifier: GBS Playbook 09 // Sven

**Operational Dual-Sieve Verification & Falsification Architecture for Grok Bot Builders**

A copy-paste Grok Bot builder playbook, a drop-in skill, and a zero-dependency CLI that classify a candidate claim or class as verified, falsified, or still open. The classification comes from two independent sieves plus a formal-status gate, and every report carries a deterministic SHA-256 receipt.

It generalizes the operational dual-sieve architecture from [BenFrohman/Hodge-Dual-Sieve](https://github.com/BenFrohman/Hodge-Dual-Sieve), *A Dual-Sieve Operational Architecture for Hodge Class Verification and Falsification* by Benjamin Stanley Frohman. There, three constructive certificates act as sufficient conditions for algebraicity, and any non-constructive obstruction or counterexample search is concentrated on the irreducible remainder that none of the certificates accepts. The same pattern applies to any rigorous claim-classification workflow: formal or semi-formal mathematics, code-correctness claims, benchmark results, security audits, replication studies, and research hypotheses.

## The pattern

| Stage (Hodge source) | Generic meaning | In this tool |
| --- | --- | --- |
| **Generation**: isolate residual classes `R^p(X)` | State the candidate claim or class precisely | `candidate.statement` |
| **Certification** (Sieve A): test Certificates I–III (locality pruning, finite-order return, coarse-graining projection) | Run constructive checks that are sufficient for the claim, each with an explicit witness | `sieve_a.checks[]` with `status` and `witness` |
| **Archiving**: record explicit cycle witnesses for classes that pass at least one certificate | Keep the witness and evidence references with the verdict | `witness`, `evidence` |
| **Targeting** (Sieve B): apply non-constructive obstructions only to the irreducible remainder `F(X)` | Search for obstructions or counterexamples where constructive checks did not close the case | `sieve_b.checks[]` with `status` and `verified` |
| **Formal ledger** | Record what the formal development actually establishes | `formal.lean_status`, semantics lock, correspondence, axiom audit, sorry-free scan, build evidence |

## Architecture

```text
                    candidate claim / class
                              |
              +---------------+---------------+
              |                               |
       SIEVE A (constructive)          SIEVE B (falsification)
       sufficient witness checks       obstruction / counterexample checks
       pass needs recorded witness     falsifies only if verified: true
              |                               |
              +---------------+---------------+
                              |
                   DUAL-SIEVE DECISION MATRIX
                              |
        +---------------------+---------------------+
        |                     |                     |
   A pass, B clear      B verified obstruction   neither closes
        |                |             |              |
        |          A not pass      A pass             |
        |          FALSIFIED   CONTRADICTION_     RESIDUAL_OPEN
        |                       CONFLICT          (+ next probes)
        v
   FORMAL-STATUS GATE
   FORMAL_OK ............. VERIFIED_FORMAL
   NOT_FORMALIZED ........ VERIFIED_AUDIT
   SCAFFOLD_ONLY/UNPROVED  EMPIRICAL_WITNESS_ONLY
     + formal claim ...... RESIDUAL_SCAFFOLD (FORMAL_OVERCLAIM)
                              |
                   JSON / text report + SHA-256 receipt
```

## Classifications

| Classification | Meaning | Exit code |
| --- | --- | --- |
| `VERIFIED_FORMAL` | Sieve A passed with a witness, Sieve B found no verified obstruction, and the formal gate is `FORMAL_OK`: `lean_status: "kernel_checked"` plus a semantics lock, verified correspondence, passed axiom audit, sorry-free scan, and recorded build evidence | 0 |
| `VERIFIED_AUDIT` | Same sieve result, with no formal development attached (`lean_status: "none"`) | 0 |
| `EMPIRICAL_WITNESS_ONLY` | Sieve A passed with a witness, but the formal gate is `SCAFFOLD_ONLY` or `UNPROVED`. The report warns that this is not a formal proof | 0 |
| `FALSIFIED` | Sieve B recorded a verified obstruction and Sieve A recorded no witness | 0 |
| `RESIDUAL_SCAFFOLD` | Sieve A passed, but the case claims `formally_verified` or `proved` while the formal gate is not `FORMAL_OK` (`FORMAL_OVERCLAIM`) | 1 |
| `RESIDUAL_OPEN` | Neither sieve closes the case. The report lists structured next probes | 1 |
| `CONTRADICTION_CONFLICT` | Sieve A recorded a witness and Sieve B recorded a verified obstruction. At least one record is wrong, so no verdict is issued | 1 |

Exit code `2` means a usage or input error: unreadable or malformed JSON, a schema-invalid case passed to `classify`, or `init` refusing to overwrite a file.

## HodgeDualSieve.lean status

`HodgeDualSieve.lean` in `BenFrohman/Hodge-Dual-Sieve` is currently a **placeholder skeleton**. It declares `ResidualClass (X : Type*)` as an abbreviation for `Unit`, defines `acceptsCoarseGraining` and `irreducibleRemainder` as `True`, and proves one elementary theorem, `sieve_soundness : acceptsCoarseGraining () → True`. It has no `Semantics.lean` and no Truth Gate / intended-correspondence lock. Hodge classes, algebraic cycles, the three certificates, and the soundness argument of the preprint are not formalized there.

So in any case that cites this development, record `formal.lean_status: "skeleton"`. The formal gate then reports `SCAFFOLD_ONLY`, and the gate can never emit `VERIFIED_FORMAL` for that case. The upstream CI result (the library builds, the sorry scan passes, and the axiom audit finds only standard axioms) shows that the skeleton compiles cleanly. It does not turn the skeleton into a formalization of the certificates. The starter case and all bundled examples that reference the upstream development use `"lean_status": "skeleton"`.

The bundled examples are illustrative workflow fixtures. They show how each classification is reached and assert no mathematical result about Hodge classes. `case_verified.json` uses placeholder formal-gate values to exercise the `VERIFIED_FORMAL` branch.

## What's inside

| Path | Purpose |
| --- | --- |
| `skill/SKILL.md` | Drop-in Grok Bot skill for dual-sieve verification and falsification, with the formal-status honesty lock |
| `scripts/dual_sieve_gate.py` | Python 3.9+ CLI, standard library only, fully offline |
| `examples/case_starter.json` | Starter Hodge residual-class case (identical to `init` output) |
| `examples/case_verified.json` | `VERIFIED_FORMAL` fixture |
| `examples/case_falsified.json` | `FALSIFIED` fixture |
| `examples/case_residual_open.json` | `RESIDUAL_OPEN` fixture with an unverified obstruction |
| `examples/case_scaffold_overclaim.json` | `RESIDUAL_SCAFFOLD` fixture: witness recorded, formal proof claimed on a skeleton |
| `examples/case_sieve_conflict.json` | `CONTRADICTION_CONFLICT` fixture |
| `examples/make_examples.py` | Regenerates the five outcome fixtures deterministically |
| `examples/dry_run.sh` | Offline dry run that checks all five outcomes, the scaffold guard, and receipt tamper detection |
| `tests/test_dual_sieve_gate.py` | `unittest` suite |
| `.github/workflows/ci.yml` | CI on `ubuntu-24.04`, Python 3.9 and 3.12 |

## 30-second offline quickstart

Requirements: Python 3.9+ and bash. No packages, no network, no tokens, no environment variables.

```bash
# from the repository root
python3 scripts/dual_sieve_gate.py init my-case.json
python3 scripts/dual_sieve_gate.py validate my-case.json
python3 scripts/dual_sieve_gate.py classify examples/case_scaffold_overclaim.json

bash examples/dry_run.sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

## CLI reference

| Command | What it does |
| --- | --- |
| `init <case.json> [--force]` | Writes a starter dual-sieve case with the three Hodge certificates, a remainder obstruction check, and `lean_status: "skeleton"`. Refuses to overwrite unless `--force` |
| `validate <case.json> [--json] [--output FILE]` | Validates the case schema: candidate, Sieve A checks, Sieve B checks, formal-status fields, provenance |
| `classify <case.json> [--json] [--output FILE]` | Runs the decision matrix and prints a text or JSON report with its SHA-256 receipt |
| `verify-receipt <report.json>` | Recomputes a JSON report's receipt and exits 1 if the report was altered |

## Case manifest

```json
{
  "schema": "gbs.dual-sieve-case.v1",
  "case_id": "hodge-residual-class-starter",
  "candidate": {"id": "alpha", "statement": "The residual class alpha in R^p(X) is algebraic."},
  "sieve_a": {
    "pass_rule": "any",
    "checks": [{"id": "certificate_I_locality_pruning", "required": true, "status": "not_run", "witness": null, "evidence": []}]
  },
  "sieve_b": {
    "restricted_to_remainder": true,
    "checks": [{"id": "obstruction_search_remainder", "status": "not_run", "verified": false, "evidence": []}]
  },
  "formal": {"lean_status": "skeleton", "claimed_level": "none"}
}
```

- Sieve A `status`: `pass`, `fail`, `inconclusive`, `not_run`. `pass_rule` is `any` (at least one counted certificate passes, the Hodge default) or `all` (every check with `required: true` passes).
- Sieve B `status`: `obstruction_found`, `no_obstruction`, `inconclusive`, `not_run`. `verified` may be `true` only with `obstruction_found`.
- `formal.lean_status`: `none`, `skeleton`, `unproved`, `kernel_checked`.
- `formal.claimed_level`: `none`, `empirical_witness`, `audit_verified`, `formally_verified`, `proved`.

## Receipts

Every report carries a receipt: SHA-256 over the canonical JSON (sorted keys, compact separators, ASCII) of the report without the receipt itself. The hashed payload contains no timestamps and no file paths, so the same case gives the same receipt on any machine and any supported Python version. Check a saved report with `verify-receipt`.

## Install the Grok Bot skill

Copy `skill/SKILL.md` into your Grok Bot skills directory as `dual-sieve-verification/SKILL.md`, then ask: "Run this candidate through the dual-sieve verification skill and classify it."

## Secrets and environment

The tool needs no secrets, tokens, or environment variables. It never touches the network and writes only the files you name with `init` or `--output`. CI scans the working tree and full git history for secret-like tokens, local machine paths, and `.env` files.

## Upstream source and licensing

- Upstream: [BenFrohman/Hodge-Dual-Sieve](https://github.com/BenFrohman/Hodge-Dual-Sieve), preprint `paper/dual_sieve_hodge.tex`. Per its `NOTICE`, the upstream Lean sources, build configuration, and scripts are Apache-2.0, and the preprint is CC BY 4.0.
- This playbook is an independent tooling layer. It contains no upstream Lean code and reproduces no preprint text beyond short names of the architecture stages and certificates.
- This repository: MIT License, Copyright (c) 2026 Benjamin Stanley Frohman. See [LICENSE](LICENSE).

## Verified results

Recorded from real local runs on Python 3.9.25, 3.12.16 and 3.13.5 (identical results).

**Unit tests** (`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`): 99 tests, 99 passed, 0 failed, 0 skipped.

```text
test_classify_invalid_case_exit_two (test_dual_sieve_gate.CliTests.test_classify_invalid_case_exit_two) ... ok
test_classify_malformed_exit_two (test_dual_sieve_gate.CliTests.test_classify_malformed_exit_two) ... ok
test_classify_output_file (test_dual_sieve_gate.CliTests.test_classify_output_file) ... ok
test_help_exit_zero (test_dual_sieve_gate.CliTests.test_help_exit_zero) ... ok
test_main_in_process (test_dual_sieve_gate.CliTests.test_main_in_process) ... ok
test_no_command_exit_two (test_dual_sieve_gate.CliTests.test_no_command_exit_two) ... ok
test_stdlib_only_imports (test_dual_sieve_gate.CliTests.test_stdlib_only_imports) ... ok
test_unknown_command_exit_two (test_dual_sieve_gate.CliTests.test_unknown_command_exit_two) ... ok
test_dry_run_passes (test_dual_sieve_gate.DryRunTests.test_dry_run_passes) ... ok
test_examples_match_generator (test_dual_sieve_gate.DryRunTests.test_examples_match_generator) ... ok
test_cli_classifications_and_exit_codes (test_dual_sieve_gate.ExampleOutcomeTests.test_cli_classifications_and_exit_codes) ... ok
test_every_classification_has_exit_code (test_dual_sieve_gate.ExampleOutcomeTests.test_every_classification_has_exit_code) ... ok
test_human_report_names_classification (test_dual_sieve_gate.ExampleOutcomeTests.test_human_report_names_classification) ... ok
test_library_classifications (test_dual_sieve_gate.ExampleOutcomeTests.test_library_classifications) ... ok
test_conflict_example (test_dual_sieve_gate.FalsifiedAndConflictTests.test_conflict_example) ... ok
test_conflict_exit_code_one (test_dual_sieve_gate.FalsifiedAndConflictTests.test_conflict_exit_code_one) ... ok
test_conflict_takes_priority_over_scaffold_guard (test_dual_sieve_gate.FalsifiedAndConflictTests.test_conflict_takes_priority_over_scaffold_guard) ... ok
test_falsified_despite_skeleton_is_allowed (test_dual_sieve_gate.FalsifiedAndConflictTests.test_falsified_despite_skeleton_is_allowed) ... ok
test_falsified_flags_contradicted_claim (test_dual_sieve_gate.FalsifiedAndConflictTests.test_falsified_flags_contradicted_claim) ... ok
test_falsified_records_verified_obstruction (test_dual_sieve_gate.FalsifiedAndConflictTests.test_falsified_records_verified_obstruction) ... ok
test_unverified_obstruction_does_not_falsify (test_dual_sieve_gate.FalsifiedAndConflictTests.test_unverified_obstruction_does_not_falsify) ... ok
test_witnessless_pass_plus_obstruction_is_falsified_not_conflict (test_dual_sieve_gate.FalsifiedAndConflictTests.test_witnessless_pass_plus_obstruction_is_falsified_not_conflict) ... ok
test_init_creates_parent_folders (test_dual_sieve_gate.InitTests.test_init_creates_parent_folders) ... ok
test_init_force_overwrites (test_dual_sieve_gate.InitTests.test_init_force_overwrites) ... ok
test_init_is_deterministic (test_dual_sieve_gate.InitTests.test_init_is_deterministic) ... ok
test_init_matches_bundled_starter (test_dual_sieve_gate.InitTests.test_init_matches_bundled_starter) ... ok
test_init_refuses_overwrite (test_dual_sieve_gate.InitTests.test_init_refuses_overwrite) ... ok
test_init_starter_has_three_hodge_certificates (test_dual_sieve_gate.InitTests.test_init_starter_has_three_hodge_certificates) ... ok
test_init_starter_records_skeleton (test_dual_sieve_gate.InitTests.test_init_starter_records_skeleton) ... ok
test_init_writes_valid_starter (test_dual_sieve_gate.InitTests.test_init_writes_valid_starter) ... ok
test_case_sha256_recorded (test_dual_sieve_gate.ReceiptTests.test_case_sha256_recorded) ... ok
test_different_cases_have_different_receipts (test_dual_sieve_gate.ReceiptTests.test_different_cases_have_different_receipts) ... ok
test_receipt_independent_of_key_order_and_whitespace (test_dual_sieve_gate.ReceiptTests.test_receipt_independent_of_key_order_and_whitespace) ... ok
test_receipt_is_deterministic (test_dual_sieve_gate.ReceiptTests.test_receipt_is_deterministic) ... ok
test_receipt_matches_canonical_hash (test_dual_sieve_gate.ReceiptTests.test_receipt_matches_canonical_hash) ... ok
test_receipt_payload_has_no_paths_or_timestamps (test_dual_sieve_gate.ReceiptTests.test_receipt_payload_has_no_paths_or_timestamps) ... ok
test_verify_receipt_detects_classification_tamper (test_dual_sieve_gate.ReceiptTests.test_verify_receipt_detects_classification_tamper) ... ok
test_verify_receipt_detects_nested_tamper (test_dual_sieve_gate.ReceiptTests.test_verify_receipt_detects_nested_tamper) ... ok
test_verify_receipt_input_error (test_dual_sieve_gate.ReceiptTests.test_verify_receipt_input_error) ... ok
test_verify_receipt_missing_receipt (test_dual_sieve_gate.ReceiptTests.test_verify_receipt_missing_receipt) ... ok
test_verify_receipt_ok (test_dual_sieve_gate.ReceiptTests.test_verify_receipt_ok) ... ok
test_verify_receipt_wrong_schema (test_dual_sieve_gate.ReceiptTests.test_verify_receipt_wrong_schema) ... ok
test_all_certificates_failed_points_to_remainder (test_dual_sieve_gate.ResidualTests.test_all_certificates_failed_points_to_remainder) ... ok
test_partial_sieve_b_is_inconclusive (test_dual_sieve_gate.ResidualTests.test_partial_sieve_b_is_inconclusive) ... ok
test_residual_recommends_pending_sieve_a_checks (test_dual_sieve_gate.ResidualTests.test_residual_recommends_pending_sieve_a_checks) ... ok
test_residual_recommends_verifying_unverified_obstruction (test_dual_sieve_gate.ResidualTests.test_residual_recommends_verifying_unverified_obstruction) ... ok
test_residual_warns_about_scaffold (test_dual_sieve_gate.ResidualTests.test_residual_warns_about_scaffold) ... ok
test_sieve_b_cleared_without_witness_is_still_open (test_dual_sieve_gate.ResidualTests.test_sieve_b_cleared_without_witness_is_still_open) ... ok
test_incomplete_gate_without_formal_claim_is_empirical_only (test_dual_sieve_gate.ScaffoldGuardTests.test_incomplete_gate_without_formal_claim_is_empirical_only) ... ok
test_kernel_checked_without_axiom_audit_is_unproved (test_dual_sieve_gate.ScaffoldGuardTests.test_kernel_checked_without_axiom_audit_is_unproved) ... ok
test_kernel_checked_without_build_evidence_is_unproved (test_dual_sieve_gate.ScaffoldGuardTests.test_kernel_checked_without_build_evidence_is_unproved) ... ok
test_kernel_checked_without_correspondence_is_unproved (test_dual_sieve_gate.ScaffoldGuardTests.test_kernel_checked_without_correspondence_is_unproved) ... ok
test_kernel_checked_without_semantics_lock_is_unproved (test_dual_sieve_gate.ScaffoldGuardTests.test_kernel_checked_without_semantics_lock_is_unproved) ... ok
test_kernel_checked_without_sorry_free_is_unproved (test_dual_sieve_gate.ScaffoldGuardTests.test_kernel_checked_without_sorry_free_is_unproved) ... ok
test_none_formalization_claiming_proved_is_overclaim (test_dual_sieve_gate.ScaffoldGuardTests.test_none_formalization_claiming_proved_is_overclaim) ... ok
test_open_case_with_formal_overclaim_stays_open_and_flags (test_dual_sieve_gate.ScaffoldGuardTests.test_open_case_with_formal_overclaim_stays_open_and_flags) ... ok
test_scaffold_overclaim_example_is_capped (test_dual_sieve_gate.ScaffoldGuardTests.test_scaffold_overclaim_example_is_capped) ... ok
test_scaffold_residual_lists_next_probe (test_dual_sieve_gate.ScaffoldGuardTests.test_scaffold_residual_lists_next_probe) ... ok
test_skeleton_claiming_proved_is_residual_scaffold (test_dual_sieve_gate.ScaffoldGuardTests.test_skeleton_claiming_proved_is_residual_scaffold) ... ok
test_skeleton_never_formal_ok (test_dual_sieve_gate.ScaffoldGuardTests.test_skeleton_never_formal_ok) ... ok
test_unproved_claiming_formal_is_residual_scaffold (test_dual_sieve_gate.ScaffoldGuardTests.test_unproved_claiming_formal_is_residual_scaffold) ... ok
test_all_bundled_examples_valid (test_dual_sieve_gate.ValidateTests.test_all_bundled_examples_valid) ... ok
test_bad_build_evidence (test_dual_sieve_gate.ValidateTests.test_bad_build_evidence) ... ok
test_bad_case_id (test_dual_sieve_gate.ValidateTests.test_bad_case_id) ... ok
test_bad_claimed_level (test_dual_sieve_gate.ValidateTests.test_bad_claimed_level) ... ok
test_bad_commit_format (test_dual_sieve_gate.ValidateTests.test_bad_commit_format) ... ok
test_bad_lean_status (test_dual_sieve_gate.ValidateTests.test_bad_lean_status) ... ok
test_bad_pass_rule (test_dual_sieve_gate.ValidateTests.test_bad_pass_rule) ... ok
test_bad_sieve_a_status (test_dual_sieve_gate.ValidateTests.test_bad_sieve_a_status) ... ok
test_bad_sieve_b_status (test_dual_sieve_gate.ValidateTests.test_bad_sieve_b_status) ... ok
test_candidate_statement_required (test_dual_sieve_gate.ValidateTests.test_candidate_statement_required) ... ok
test_cli_invalid_exit_one (test_dual_sieve_gate.ValidateTests.test_cli_invalid_exit_one) ... ok
test_cli_json_output (test_dual_sieve_gate.ValidateTests.test_cli_json_output) ... ok
test_cli_malformed_json_exit_two (test_dual_sieve_gate.ValidateTests.test_cli_malformed_json_exit_two) ... ok
test_cli_missing_file_exit_two (test_dual_sieve_gate.ValidateTests.test_cli_missing_file_exit_two) ... ok
test_cli_output_file (test_dual_sieve_gate.ValidateTests.test_cli_output_file) ... ok
test_cli_valid_exit_zero (test_dual_sieve_gate.ValidateTests.test_cli_valid_exit_zero) ... ok
test_duplicate_check_ids_rejected (test_dual_sieve_gate.ValidateTests.test_duplicate_check_ids_rejected) ... ok
test_empty_sieve_a_checks (test_dual_sieve_gate.ValidateTests.test_empty_sieve_a_checks) ... ok
test_evidence_must_be_string_list (test_dual_sieve_gate.ValidateTests.test_evidence_must_be_string_list) ... ok
test_formal_flags_must_be_boolean (test_dual_sieve_gate.ValidateTests.test_formal_flags_must_be_boolean) ... ok
test_missing_required_sections (test_dual_sieve_gate.ValidateTests.test_missing_required_sections) ... ok
test_pass_without_witness_warns (test_dual_sieve_gate.ValidateTests.test_pass_without_witness_warns) ... ok
test_top_level_must_be_object (test_dual_sieve_gate.ValidateTests.test_top_level_must_be_object) ... ok
test_unknown_field_rejected (test_dual_sieve_gate.ValidateTests.test_unknown_field_rejected) ... ok
test_unknown_nested_field_rejected (test_dual_sieve_gate.ValidateTests.test_unknown_nested_field_rejected) ... ok
test_unverified_obstruction_warns (test_dual_sieve_gate.ValidateTests.test_unverified_obstruction_warns) ... ok
test_verified_without_obstruction_rejected (test_dual_sieve_gate.ValidateTests.test_verified_without_obstruction_rejected) ... ok
test_witness_must_be_string_or_null (test_dual_sieve_gate.ValidateTests.test_witness_must_be_string_or_null) ... ok
test_wrong_schema (test_dual_sieve_gate.ValidateTests.test_wrong_schema) ... ok
test_all_rule_ignores_optional_checks (test_dual_sieve_gate.VerifiedTests.test_all_rule_ignores_optional_checks) ... ok
test_all_rule_requires_every_required_certificate (test_dual_sieve_gate.VerifiedTests.test_all_rule_requires_every_required_certificate) ... ok
test_all_rule_with_no_required_checks_never_passes (test_dual_sieve_gate.VerifiedTests.test_all_rule_with_no_required_checks_never_passes) ... ok
test_any_rule_one_certificate_suffices (test_dual_sieve_gate.VerifiedTests.test_any_rule_one_certificate_suffices) ... ok
test_empirical_only_exit_zero (test_dual_sieve_gate.VerifiedTests.test_empirical_only_exit_zero) ... ok
test_no_formalization_gives_verified_audit (test_dual_sieve_gate.VerifiedTests.test_no_formalization_gives_verified_audit) ... ok
test_pass_without_witness_does_not_verify (test_dual_sieve_gate.VerifiedTests.test_pass_without_witness_does_not_verify) ... ok
test_verified_formal_gate_ok (test_dual_sieve_gate.VerifiedTests.test_verified_formal_gate_ok) ... ok
test_witness_with_skeleton_and_no_formal_claim_is_empirical_only (test_dual_sieve_gate.VerifiedTests.test_witness_with_skeleton_and_no_formal_claim_is_empirical_only) ... ok

----------------------------------------------------------------------
Ran 99 tests in 2.525s

OK
```

**Offline dry run** (`bash examples/dry_run.sh`): exit 0.

```text
== 1. init: write a starter dual-sieve case (Hodge residual class)
wrote starter dual-sieve case: case.json
  ok   starter case validates (exit 0)
  ok   bundled starter case validates (exit 0)
  ok   starter case is RESIDUAL_OPEN (nothing run yet) (exit 1)
  ok   init refuses to overwrite without --force (exit 2)

== 2. validate: every bundled example is schema-valid
  ok   case_verified.json validates (exit 0)
  ok   case_falsified.json validates (exit 0)
  ok   case_residual_open.json validates (exit 0)
  ok   case_scaffold_overclaim.json validates (exit 0)
  ok   case_sieve_conflict.json validates (exit 0)

== 3. classify: the five classification outcomes
  ok   case_verified.json -> VERIFIED_FORMAL (exit 0)
  ok   case_falsified.json -> FALSIFIED (exit 0)
  ok   case_residual_open.json -> RESIDUAL_OPEN (exit 1)
  ok   case_scaffold_overclaim.json -> RESIDUAL_SCAFFOLD (exit 1)
  ok   case_sieve_conflict.json -> CONTRADICTION_CONFLICT (exit 1)

== 4. scaffold-overclaim guard: a Lean skeleton never yields a formal verification
  ok   formal gate reports SCAFFOLD_ONLY and classification is not VERIFIED_FORMAL

== 5. receipts are deterministic and detect tampering
  ok   two runs produce byte-identical reports
  ok   receipt verifies (exit 0)
  ok   tampered report fails receipt check (exit 1)

== 6. examples match their generator
  ok   case_verified.json matches generator
  ok   case_falsified.json matches generator
  ok   case_residual_open.json matches generator
  ok   case_scaffold_overclaim.json matches generator
  ok   case_sieve_conflict.json matches generator

Dry run complete: five outcomes classified, scaffold overclaim capped, receipts verified, tampering detected.
```

**Receipts** (`classify <case> --json`), stable across the three Python versions:

| Case | Classification | Receipt (sha256) |
| --- | --- | --- |
| `examples/case_verified.json` | `VERIFIED_FORMAL` | `2f546066939304b5905b684adc100f81f3febc28cec4c3180ede5e59fe83238f` |
| `examples/case_falsified.json` | `FALSIFIED` | `2c1590fbfd43a1aa753a274cbf36781ea0a9a87a163ba8cfa95ccd9138625887` |
| `examples/case_residual_open.json` | `RESIDUAL_OPEN` | `ff2b570854d7d5cdcf20ec1b0f2f5e10def19fcb3c2d4252a80719cffe513952` |
| `examples/case_scaffold_overclaim.json` | `RESIDUAL_SCAFFOLD` | `f5a1a590aade800a1d8b6d7bb9d5d9d43786417a9daf1b04808ad75417ddd8a3` |
| `examples/case_sieve_conflict.json` | `CONTRADICTION_CONFLICT` | `8e9d38a3f2735c6c99addaef76d2963bc9d25b8ec5357b10ff52b6dccd1e9053` |
| `examples/case_starter.json` | `RESIDUAL_OPEN` | `1a9f3064b35dbf7ee6edd8624d8c49d70b9de8c6ff84196d8604fe6a24911074` |

