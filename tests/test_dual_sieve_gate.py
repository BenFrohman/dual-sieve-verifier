#!/usr/bin/env python3
"""Tests for GBS Playbook 09 // Sven dual-sieve gate. Python 3.9+, stdlib unittest."""
import copy
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"
sys.path.insert(0, str(SCRIPTS))

import dual_sieve_gate as g  # noqa: E402

GATE = str(SCRIPTS / "dual_sieve_gate.py")


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def run_cli(*args):
    proc = subprocess.run([sys.executable, GATE] + list(args), capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def classify(case):
    errors, _ = g.validate_case(case)
    assert not errors, errors
    return g.classify_case(case)


def a_set(case, cid, status, witness=None):
    for c in case["sieve_a"]["checks"]:
        if c["id"] == cid:
            c["status"] = status
            c["witness"] = witness
            return case
    raise KeyError(cid)


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dsv-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, obj):
        p = self.tmp / name
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
        return str(p)


class InitTests(TempDirCase):
    def test_init_writes_valid_starter(self):
        out = self.tmp / "case.json"
        code, stdout, _ = run_cli("init", str(out))
        self.assertEqual(code, 0)
        self.assertIn("wrote starter", stdout)
        case = json.loads(out.read_text())
        self.assertEqual(g.validate_case(case), ([], []))
        self.assertEqual(case["schema"], g.CASE_SCHEMA)

    def test_init_matches_bundled_starter(self):
        out = self.tmp / "case.json"
        run_cli("init", str(out))
        self.assertEqual(out.read_bytes(), (EXAMPLES / "case_starter.json").read_bytes())

    def test_init_starter_has_three_hodge_certificates(self):
        ids = [c["id"] for c in g.STARTER_CASE["sieve_a"]["checks"]]
        self.assertEqual(ids, ["certificate_I_locality_pruning", "certificate_II_finite_order_return",
                               "certificate_III_coarse_graining"])
        self.assertEqual(g.STARTER_CASE["sieve_a"]["pass_rule"], "any")

    def test_init_starter_records_skeleton(self):
        self.assertEqual(g.STARTER_CASE["formal"]["lean_status"], "skeleton")
        self.assertEqual(g.formal_gate(g.STARTER_CASE["formal"])[0], "SCAFFOLD_ONLY")

    def test_init_refuses_overwrite(self):
        out = self.tmp / "case.json"
        out.write_text("keep me")
        code, _, err = run_cli("init", str(out))
        self.assertEqual(code, 2)
        self.assertIn("refusing to overwrite", err)
        self.assertEqual(out.read_text(), "keep me")

    def test_init_force_overwrites(self):
        out = self.tmp / "case.json"
        out.write_text("old")
        code, _, _ = run_cli("init", str(out), "--force")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.read_text())["schema"], g.CASE_SCHEMA)

    def test_init_creates_parent_folders(self):
        out = self.tmp / "a" / "b" / "case.json"
        code, _, _ = run_cli("init", str(out))
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())

    def test_init_is_deterministic(self):
        a, b = self.tmp / "a.json", self.tmp / "b.json"
        run_cli("init", str(a))
        run_cli("init", str(b))
        self.assertEqual(a.read_bytes(), b.read_bytes())


class ValidateTests(TempDirCase):
    def errors(self, case):
        return g.validate_case(case)[0]

    def test_all_bundled_examples_valid(self):
        for name in ["case_starter.json", "case_verified.json", "case_falsified.json", "case_residual_open.json",
                     "case_scaffold_overclaim.json", "case_sieve_conflict.json"]:
            with self.subTest(name=name):
                self.assertEqual(g.validate_case(load(name))[0], [])

    def test_cli_valid_exit_zero(self):
        code, out, _ = run_cli("validate", str(EXAMPLES / "case_verified.json"))
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("VALID"))

    def test_top_level_must_be_object(self):
        self.assertTrue(self.errors([]))

    def test_wrong_schema(self):
        c = load("case_starter.json")
        c["schema"] = "other"
        self.assertTrue(any("schema" in e for e in self.errors(c)))

    def test_missing_required_sections(self):
        for key in ("candidate", "sieve_a", "sieve_b", "formal", "case_id"):
            with self.subTest(key=key):
                c = load("case_starter.json")
                del c[key]
                self.assertTrue(any("missing required field '" + key + "'" in e for e in self.errors(c)))

    def test_unknown_field_rejected(self):
        c = load("case_starter.json")
        c["surprise"] = 1
        self.assertTrue(any("unknown field 'surprise'" in e for e in self.errors(c)))

    def test_unknown_nested_field_rejected(self):
        c = load("case_starter.json")
        c["sieve_a"]["checks"][0]["extra"] = True
        self.assertTrue(any("unknown field 'extra'" in e for e in self.errors(c)))

    def test_bad_case_id(self):
        c = load("case_starter.json")
        c["case_id"] = "bad id with spaces"
        self.assertTrue(any("case_id" in e for e in self.errors(c)))

    def test_candidate_statement_required(self):
        c = load("case_starter.json")
        c["candidate"]["statement"] = ""
        self.assertTrue(any("statement" in e for e in self.errors(c)))

    def test_bad_pass_rule(self):
        c = load("case_starter.json")
        c["sieve_a"]["pass_rule"] = "most"
        self.assertTrue(any("pass_rule" in e for e in self.errors(c)))

    def test_empty_sieve_a_checks(self):
        c = load("case_starter.json")
        c["sieve_a"]["checks"] = []
        self.assertTrue(any("non-empty list" in e for e in self.errors(c)))

    def test_bad_sieve_a_status(self):
        c = load("case_starter.json")
        c["sieve_a"]["checks"][0]["status"] = "proved"
        self.assertTrue(any("status" in e for e in self.errors(c)))

    def test_bad_sieve_b_status(self):
        c = load("case_starter.json")
        c["sieve_b"]["checks"][0]["status"] = "pass"
        self.assertTrue(any("status" in e for e in self.errors(c)))

    def test_verified_without_obstruction_rejected(self):
        c = load("case_starter.json")
        c["sieve_b"]["checks"][0]["verified"] = True
        self.assertTrue(any("verified" in e for e in self.errors(c)))

    def test_duplicate_check_ids_rejected(self):
        c = load("case_starter.json")
        c["sieve_b"]["checks"][0]["id"] = "certificate_I_locality_pruning"
        self.assertTrue(any("duplicate check id" in e for e in self.errors(c)))

    def test_bad_lean_status(self):
        c = load("case_starter.json")
        c["formal"]["lean_status"] = "proven"
        self.assertTrue(any("lean_status" in e for e in self.errors(c)))

    def test_bad_claimed_level(self):
        c = load("case_starter.json")
        c["formal"]["claimed_level"] = "definitely"
        self.assertTrue(any("claimed_level" in e for e in self.errors(c)))

    def test_formal_flags_must_be_boolean(self):
        c = load("case_verified.json")
        c["formal"]["semantics_lock"] = "yes"
        self.assertTrue(any("semantics_lock" in e for e in self.errors(c)))

    def test_bad_commit_format(self):
        c = load("case_verified.json")
        c["formal"]["lean_commit"] = "XYZ"
        self.assertTrue(any("lean_commit" in e for e in self.errors(c)))

    def test_bad_build_evidence(self):
        c = load("case_verified.json")
        c["formal"]["build_evidence"]["kind"] = "rumor"
        self.assertTrue(any("kind" in e for e in self.errors(c)))
        c = load("case_verified.json")
        c["formal"]["build_evidence"]["sha256"] = "abc"
        self.assertTrue(any("sha256" in e for e in self.errors(c)))

    def test_witness_must_be_string_or_null(self):
        c = load("case_starter.json")
        c["sieve_a"]["checks"][0]["witness"] = 5
        self.assertTrue(any("witness" in e for e in self.errors(c)))

    def test_evidence_must_be_string_list(self):
        c = load("case_starter.json")
        c["sieve_a"]["checks"][0]["evidence"] = "paper"
        self.assertTrue(any("evidence" in e for e in self.errors(c)))

    def test_pass_without_witness_warns(self):
        c = load("case_starter.json")
        a_set(c, "certificate_I_locality_pruning", "pass", None)
        errors, warnings = g.validate_case(c)
        self.assertEqual(errors, [])
        self.assertTrue(any("without a recorded witness" in w for w in warnings))

    def test_unverified_obstruction_warns(self):
        _, warnings = g.validate_case(load("case_residual_open.json"))
        self.assertTrue(any("not verified" in w for w in warnings))

    def test_cli_invalid_exit_one(self):
        c = load("case_starter.json")
        c["schema"] = "other"
        code, out, _ = run_cli("validate", self.write("bad.json", c))
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("INVALID"))

    def test_cli_json_output(self):
        code, out, _ = run_cli("validate", str(EXAMPLES / "case_starter.json"), "--json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["valid"])

    def test_cli_output_file(self):
        out = self.tmp / "reports" / "v.txt"
        code, stdout, _ = run_cli("validate", str(EXAMPLES / "case_starter.json"), "--output", str(out))
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "")
        self.assertTrue(out.read_text().startswith("VALID"))

    def test_cli_missing_file_exit_two(self):
        code, _, err = run_cli("validate", str(self.tmp / "nope.json"))
        self.assertEqual(code, 2)
        self.assertIn("file not found", err)

    def test_cli_malformed_json_exit_two(self):
        code, _, err = run_cli("validate", self.write("m.json", "{not json"))
        self.assertEqual(code, 2)
        self.assertIn("malformed JSON", err)


class ExampleOutcomeTests(unittest.TestCase):
    EXPECTED = {
        "case_verified.json": ("VERIFIED_FORMAL", 0),
        "case_falsified.json": ("FALSIFIED", 0),
        "case_residual_open.json": ("RESIDUAL_OPEN", 1),
        "case_scaffold_overclaim.json": ("RESIDUAL_SCAFFOLD", 1),
        "case_sieve_conflict.json": ("CONTRADICTION_CONFLICT", 1),
        "case_starter.json": ("RESIDUAL_OPEN", 1),
    }

    def test_library_classifications(self):
        for name, (want, _) in self.EXPECTED.items():
            with self.subTest(name=name):
                self.assertEqual(classify(load(name))["classification"], want)

    def test_cli_classifications_and_exit_codes(self):
        for name, (want, want_exit) in self.EXPECTED.items():
            with self.subTest(name=name):
                code, out, _ = run_cli("classify", str(EXAMPLES / name), "--json")
                self.assertEqual(code, want_exit)
                self.assertEqual(json.loads(out)["classification"], want)

    def test_human_report_names_classification(self):
        code, out, _ = run_cli("classify", str(EXAMPLES / "case_falsified.json"))
        self.assertEqual(code, 0)
        self.assertIn("CLASSIFICATION: FALSIFIED", out)
        self.assertIn("Receipt (sha256):", out)

    def test_every_classification_has_exit_code(self):
        self.assertEqual(set(g.EXIT_BY_CLASSIFICATION), set(g.CLASSIFICATIONS))


class VerifiedTests(unittest.TestCase):
    def test_verified_formal_gate_ok(self):
        r = classify(load("case_verified.json"))
        self.assertEqual(r["formal"]["gate"], "FORMAL_OK")
        self.assertFalse(r["formal"]["overclaim"])
        self.assertEqual(r["warnings"], [])

    def test_any_rule_one_certificate_suffices(self):
        r = classify(load("case_verified.json"))
        self.assertEqual(r["sieve_a"]["passing_checks"], ["certificate_III_coarse_graining"])
        self.assertTrue(r["sieve_a"]["passed"])

    def test_all_rule_requires_every_required_certificate(self):
        c = load("case_verified.json")
        c["sieve_a"]["pass_rule"] = "all"
        self.assertEqual(classify(c)["classification"], "RESIDUAL_OPEN")
        for cid in ("certificate_I_locality_pruning", "certificate_II_finite_order_return"):
            a_set(c, cid, "pass", "fixture witness")
        self.assertEqual(classify(c)["classification"], "VERIFIED_FORMAL")

    def test_all_rule_ignores_optional_checks(self):
        c = load("case_verified.json")
        c["sieve_a"]["pass_rule"] = "all"
        for cid in ("certificate_I_locality_pruning", "certificate_II_finite_order_return"):
            a_set(c, cid, "pass", "fixture witness")
        c["sieve_a"]["checks"].append({"id": "optional_extra", "required": False, "status": "not_run",
                                       "witness": None, "evidence": []})
        self.assertEqual(classify(c)["classification"], "VERIFIED_FORMAL")

    def test_all_rule_with_no_required_checks_never_passes(self):
        c = load("case_verified.json")
        c["sieve_a"]["pass_rule"] = "all"
        for chk in c["sieve_a"]["checks"]:
            chk["required"] = False
        r = classify(c)
        self.assertFalse(r["sieve_a"]["passed"])
        self.assertEqual(r["classification"], "RESIDUAL_OPEN")

    def test_pass_without_witness_does_not_verify(self):
        c = load("case_verified.json")
        a_set(c, "certificate_III_coarse_graining", "pass", None)
        r = classify(c)
        self.assertEqual(r["classification"], "RESIDUAL_OPEN")
        self.assertEqual(r["sieve_a"]["pass_without_witness"], ["certificate_III_coarse_graining"])

    def test_no_formalization_gives_verified_audit(self):
        c = load("case_verified.json")
        c["formal"].update({"lean_status": "none", "claimed_level": "audit_verified", "build_evidence": None,
                            "semantics_lock": False, "correspondence_verified": False,
                            "axiom_audit_passed": False, "sorry_free": False, "lean_commit": None})
        r = classify(c)
        self.assertEqual(r["classification"], "VERIFIED_AUDIT")
        self.assertEqual(r["formal"]["gate"], "NOT_FORMALIZED")

    def test_witness_with_skeleton_and_no_formal_claim_is_empirical_only(self):
        c = load("case_scaffold_overclaim.json")
        c["formal"]["claimed_level"] = "empirical_witness"
        r = classify(c)
        self.assertEqual(r["classification"], "EMPIRICAL_WITNESS_ONLY")
        self.assertEqual(r["formal"]["gate"], "SCAFFOLD_ONLY")
        self.assertTrue(any("not a formal proof" in w for w in r["warnings"]))

    def test_empirical_only_exit_zero(self):
        c = load("case_scaffold_overclaim.json")
        c["formal"]["claimed_level"] = "none"
        self.assertEqual(g.EXIT_BY_CLASSIFICATION[classify(c)["classification"]], 0)
        self.assertEqual(classify(c)["classification"], "EMPIRICAL_WITNESS_ONLY")


class ScaffoldGuardTests(unittest.TestCase):
    def formal_variant(self, **changes):
        c = load("case_verified.json")
        c["formal"].update(changes)
        return c

    def test_scaffold_overclaim_example_is_capped(self):
        r = classify(load("case_scaffold_overclaim.json"))
        self.assertEqual(r["classification"], "RESIDUAL_SCAFFOLD")
        self.assertEqual(r["formal"]["gate"], "SCAFFOLD_ONLY")
        self.assertTrue(r["formal"]["overclaim"])
        self.assertIn("FORMAL_OVERCLAIM", [f["code"] for f in r["findings"]])

    def test_skeleton_never_formal_ok(self):
        c = self.formal_variant(lean_status="skeleton")
        self.assertEqual(g.formal_gate(c["formal"])[0], "SCAFFOLD_ONLY")
        self.assertNotEqual(classify(c)["classification"], "VERIFIED_FORMAL")

    def test_skeleton_claiming_proved_is_residual_scaffold(self):
        c = self.formal_variant(lean_status="skeleton", claimed_level="proved")
        self.assertEqual(classify(c)["classification"], "RESIDUAL_SCAFFOLD")

    def test_unproved_claiming_formal_is_residual_scaffold(self):
        c = self.formal_variant(lean_status="unproved")
        r = classify(c)
        self.assertEqual(r["formal"]["gate"], "UNPROVED")
        self.assertEqual(r["classification"], "RESIDUAL_SCAFFOLD")

    def test_kernel_checked_without_semantics_lock_is_unproved(self):
        c = self.formal_variant(semantics_lock=False)
        r = classify(c)
        self.assertEqual(r["formal"]["gate"], "UNPROVED")
        self.assertTrue(any("Semantics.lean" in x for x in r["formal"]["gate_reasons"]))
        self.assertEqual(r["classification"], "RESIDUAL_SCAFFOLD")

    def test_kernel_checked_without_correspondence_is_unproved(self):
        c = self.formal_variant(correspondence_verified=False)
        self.assertEqual(classify(c)["formal"]["gate"], "UNPROVED")

    def test_kernel_checked_without_axiom_audit_is_unproved(self):
        c = self.formal_variant(axiom_audit_passed=False)
        self.assertEqual(classify(c)["formal"]["gate"], "UNPROVED")

    def test_kernel_checked_without_sorry_free_is_unproved(self):
        c = self.formal_variant(sorry_free=False)
        self.assertEqual(classify(c)["formal"]["gate"], "UNPROVED")

    def test_kernel_checked_without_build_evidence_is_unproved(self):
        c = self.formal_variant(build_evidence=None)
        self.assertEqual(classify(c)["formal"]["gate"], "UNPROVED")

    def test_incomplete_gate_without_formal_claim_is_empirical_only(self):
        c = self.formal_variant(semantics_lock=False, claimed_level="empirical_witness")
        self.assertEqual(classify(c)["classification"], "EMPIRICAL_WITNESS_ONLY")

    def test_none_formalization_claiming_proved_is_overclaim(self):
        c = self.formal_variant(lean_status="none", claimed_level="proved")
        self.assertEqual(classify(c)["classification"], "RESIDUAL_SCAFFOLD")

    def test_open_case_with_formal_overclaim_stays_open_and_flags(self):
        c = load("case_residual_open.json")
        c["formal"]["claimed_level"] = "formally_verified"
        r = classify(c)
        self.assertEqual(r["classification"], "RESIDUAL_OPEN")
        self.assertIn("FORMAL_OVERCLAIM", [f["code"] for f in r["findings"]])

    def test_scaffold_residual_lists_next_probe(self):
        r = classify(load("case_scaffold_overclaim.json"))
        self.assertTrue(any("Semantics.lean" in p for p in r["next_probes"]))


class FalsifiedAndConflictTests(unittest.TestCase):
    def test_falsified_records_verified_obstruction(self):
        r = classify(load("case_falsified.json"))
        self.assertEqual(r["classification"], "FALSIFIED")
        self.assertEqual(r["sieve_b"]["verified_obstructions"], ["obstruction_search_remainder"])
        self.assertIn("VERIFIED_OBSTRUCTION", [f["code"] for f in r["findings"]])

    def test_unverified_obstruction_does_not_falsify(self):
        c = load("case_falsified.json")
        c["sieve_b"]["checks"][0]["verified"] = False
        self.assertEqual(classify(c)["classification"], "RESIDUAL_OPEN")

    def test_falsified_despite_skeleton_is_allowed(self):
        r = classify(load("case_falsified.json"))
        self.assertEqual(r["formal"]["gate"], "SCAFFOLD_ONLY")
        self.assertEqual(r["classification"], "FALSIFIED")

    def test_falsified_flags_contradicted_claim(self):
        c = load("case_falsified.json")
        c["formal"]["claimed_level"] = "empirical_witness"
        self.assertIn("CLAIM_CONTRADICTED", [f["code"] for f in classify(c)["findings"]])

    def test_conflict_example(self):
        r = classify(load("case_sieve_conflict.json"))
        self.assertEqual(r["classification"], "CONTRADICTION_CONFLICT")
        self.assertIn("CONTRADICTION_CONFLICT", [f["code"] for f in r["findings"]])
        self.assertTrue(r["next_probes"])

    def test_conflict_takes_priority_over_scaffold_guard(self):
        c = load("case_sieve_conflict.json")
        c["formal"]["claimed_level"] = "formally_verified"
        self.assertEqual(classify(c)["classification"], "CONTRADICTION_CONFLICT")

    def test_witnessless_pass_plus_obstruction_is_falsified_not_conflict(self):
        c = load("case_sieve_conflict.json")
        a_set(c, "certificate_II_finite_order_return", "pass", None)
        self.assertEqual(classify(c)["classification"], "FALSIFIED")

    def test_conflict_exit_code_one(self):
        code, _, _ = run_cli("classify", str(EXAMPLES / "case_sieve_conflict.json"))
        self.assertEqual(code, 1)


class ResidualTests(unittest.TestCase):
    def test_residual_recommends_pending_sieve_a_checks(self):
        r = classify(load("case_residual_open.json"))
        joined = " ".join(r["next_probes"])
        self.assertIn("certificate_II_finite_order_return", joined)
        self.assertIn("certificate_III_coarse_graining", joined)

    def test_residual_recommends_verifying_unverified_obstruction(self):
        r = classify(load("case_residual_open.json"))
        self.assertTrue(any("unverified obstruction" in p for p in r["next_probes"]))

    def test_residual_warns_about_scaffold(self):
        r = classify(load("case_residual_open.json"))
        self.assertTrue(any("SCAFFOLD_ONLY" in p for p in r["next_probes"]))

    def test_all_certificates_failed_points_to_remainder(self):
        r = classify(load("case_falsified.json"))
        c = load("case_falsified.json")
        c["sieve_b"]["checks"][0].update({"status": "no_obstruction", "verified": False})
        r = classify(c)
        self.assertEqual(r["classification"], "RESIDUAL_OPEN")
        self.assertTrue(any("irreducible remainder" in p for p in r["next_probes"]))

    def test_sieve_b_cleared_without_witness_is_still_open(self):
        c = load("case_residual_open.json")
        c["sieve_b"]["checks"][0].update({"status": "no_obstruction", "verified": False})
        r = classify(c)
        self.assertEqual(r["sieve_b"]["outcome"], "cleared")
        self.assertEqual(r["classification"], "RESIDUAL_OPEN")

    def test_partial_sieve_b_is_inconclusive(self):
        c = load("case_residual_open.json")
        c["sieve_b"]["checks"].append({"id": "second_obstruction", "status": "no_obstruction",
                                       "verified": False, "evidence": []})
        c["sieve_b"]["checks"][0].update({"status": "no_obstruction", "verified": False})
        c["sieve_b"]["checks"].append({"id": "third_obstruction", "status": "not_run",
                                       "verified": False, "evidence": []})
        self.assertEqual(classify(c)["sieve_b"]["outcome"], "inconclusive")


class ReceiptTests(TempDirCase):
    def report(self, name="case_verified.json"):
        out = self.tmp / (name + ".report.json")
        run_cli("classify", str(EXAMPLES / name), "--json", "--output", str(out))
        return out

    def test_receipt_matches_canonical_hash(self):
        r = classify(load("case_verified.json"))
        payload = {k: v for k, v in r.items() if k != "receipt"}
        canon = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(r["receipt"]["sha256"], hashlib.sha256(canon.encode("ascii")).hexdigest())

    def test_receipt_is_deterministic(self):
        a = self.report()
        b = self.tmp / "again.json"
        run_cli("classify", str(EXAMPLES / "case_verified.json"), "--json", "--output", str(b))
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_receipt_independent_of_key_order_and_whitespace(self):
        case = load("case_verified.json")
        reordered = self.write("reordered.json", json.dumps(dict(reversed(list(case.items()))), indent=4))
        _, out1, _ = run_cli("classify", str(EXAMPLES / "case_verified.json"), "--json")
        _, out2, _ = run_cli("classify", reordered, "--json")
        self.assertEqual(json.loads(out1)["receipt"], json.loads(out2)["receipt"])

    def test_different_cases_have_different_receipts(self):
        a = classify(load("case_verified.json"))["receipt"]["sha256"]
        b = classify(load("case_falsified.json"))["receipt"]["sha256"]
        self.assertNotEqual(a, b)

    def test_receipt_payload_has_no_paths_or_timestamps(self):
        r = classify(load("case_verified.json"))
        text = json.dumps(r)
        for bad in ("/work" + "space", "/ho" + "me/", "/tmp", str(ROOT)):
            self.assertNotIn(bad, text)
        for key in ("timestamp", "generated_at", "time", "path", "file"):
            self.assertNotIn(key, r)

    def test_verify_receipt_ok(self):
        code, out, _ = run_cli("verify-receipt", str(self.report()))
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("OK: receipt verified"))

    def test_verify_receipt_detects_classification_tamper(self):
        p = self.report()
        r = json.loads(p.read_text())
        r["classification"] = "FALSIFIED"
        p.write_text(json.dumps(r))
        code, out, _ = run_cli("verify-receipt", str(p))
        self.assertEqual(code, 1)
        self.assertIn("mismatch", out)

    def test_verify_receipt_detects_nested_tamper(self):
        p = self.report("case_scaffold_overclaim.json")
        r = json.loads(p.read_text())
        r["formal"]["gate"] = "FORMAL_OK"
        p.write_text(json.dumps(r))
        self.assertEqual(run_cli("verify-receipt", str(p))[0], 1)

    def test_verify_receipt_missing_receipt(self):
        p = self.report()
        r = json.loads(p.read_text())
        del r["receipt"]
        p.write_text(json.dumps(r))
        code, out, _ = run_cli("verify-receipt", str(p))
        self.assertEqual(code, 1)
        self.assertIn("no receipt", out)

    def test_verify_receipt_wrong_schema(self):
        code, out, _ = run_cli("verify-receipt", str(EXAMPLES / "case_verified.json"))
        self.assertEqual(code, 1)
        self.assertIn("not a", out)

    def test_verify_receipt_input_error(self):
        self.assertEqual(run_cli("verify-receipt", str(self.tmp / "missing.json"))[0], 2)
        self.assertEqual(run_cli("verify-receipt", self.write("m.json", "[1,"))[0], 2)

    def test_case_sha256_recorded(self):
        r = classify(load("case_verified.json"))
        self.assertEqual(r["case_sha256"], g.sha256_of(load("case_verified.json")))


class CliTests(TempDirCase):
    def test_no_command_exit_two(self):
        self.assertEqual(run_cli()[0], 2)

    def test_unknown_command_exit_two(self):
        self.assertEqual(run_cli("frobnicate")[0], 2)

    def test_help_exit_zero(self):
        code, out, _ = run_cli("--help")
        self.assertEqual(code, 0)
        for cmd in ("init", "validate", "classify", "verify-receipt"):
            self.assertIn(cmd, out)

    def test_classify_invalid_case_exit_two(self):
        c = load("case_starter.json")
        del c["formal"]
        code, _, err = run_cli("classify", self.write("bad.json", c))
        self.assertEqual(code, 2)
        self.assertIn("schema validation", err)

    def test_classify_malformed_exit_two(self):
        self.assertEqual(run_cli("classify", self.write("m.json", "{"))[0], 2)

    def test_classify_output_file(self):
        out = self.tmp / "r.json"
        run_cli("classify", str(EXAMPLES / "case_verified.json"), "--json", "--output", str(out))
        self.assertEqual(json.loads(out.read_text())["classification"], "VERIFIED_FORMAL")

    def test_main_in_process(self):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            code = g.main(["classify", str(EXAMPLES / "case_residual_open.json")])
        self.assertEqual(code, 1)
        self.assertIn("RESIDUAL_OPEN", buf.getvalue())

    def test_stdlib_only_imports(self):
        src = (SCRIPTS / "dual_sieve_gate.py").read_text()
        imports = [l.split()[1].split(".")[0] for l in src.splitlines()
                   if l.startswith("import ") or l.startswith("from ")]
        allowed = set(getattr(sys, "stdlib_module_names", ())) or {
            "argparse", "copy", "hashlib", "json", "re", "sys", "pathlib"}
        for mod in imports:
            self.assertIn(mod, allowed)


class DryRunTests(unittest.TestCase):
    def test_dry_run_passes(self):
        proc = subprocess.run(["bash", str(EXAMPLES / "dry_run.sh")], capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Dry run complete", proc.stdout)
        self.assertNotIn("FAIL", proc.stdout)
        for outcome in ("VERIFIED_FORMAL", "FALSIFIED", "RESIDUAL_OPEN", "RESIDUAL_SCAFFOLD", "CONTRADICTION_CONFLICT"):
            self.assertIn(outcome, proc.stdout)
        self.assertIn("tampered report fails receipt check", proc.stdout)

    def test_examples_match_generator(self):
        tmp = Path(tempfile.mkdtemp(prefix="dsv-gen-"))
        try:
            subprocess.run([sys.executable, str(EXAMPLES / "make_examples.py"), str(tmp)], check=True,
                           capture_output=True)
            for f in sorted(tmp.glob("*.json")):
                self.assertEqual(f.read_bytes(), (EXAMPLES / f.name).read_bytes(), f.name)
            self.assertEqual(len(list(tmp.glob("*.json"))), 5)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
