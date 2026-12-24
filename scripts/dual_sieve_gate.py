#!/usr/bin/env python3
"""GBS Playbook 09 // Sven - dual-sieve verification and falsification gate.

Classifies a candidate claim or class with two independent sieves:

  Sieve A  constructive / verification sieve: sufficient witness checks.
  Sieve B  falsification sieve: obstruction or counterexample checks.

Anything neither sieve closes is RESIDUAL_OPEN. A formal-status ledger keeps a
placeholder Lean skeleton or an unproved development from ever being reported
as a formal verification.

Python 3.9+, standard library only. Offline: no network, no tokens, no
environment variables required.

Exit codes:
  0  done (validate: valid; classify: VERIFIED_FORMAL, VERIFIED_AUDIT,
     EMPIRICAL_WITNESS_ONLY, or FALSIFIED; verify-receipt: match)
  1  open or inconsistent result (validate: invalid; classify:
     RESIDUAL_SCAFFOLD, RESIDUAL_OPEN, or CONTRADICTION_CONFLICT;
     verify-receipt: mismatch)
  2  usage or input error (unreadable file, malformed JSON, schema-invalid
     case for classify, existing output for init without --force)
"""
import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

TOOL = "dual-sieve-verifier/dual_sieve_gate"
VERSION = "1.0.0"
CASE_SCHEMA = "gbs.dual-sieve-case.v1"
REPORT_SCHEMA = "gbs.dual-sieve-report.v1"
RECEIPT_SCHEMA = "gbs.dual-sieve-receipt.v1"

SIEVE_A_STATUSES = ("pass", "fail", "inconclusive", "not_run")
SIEVE_B_STATUSES = ("obstruction_found", "no_obstruction", "inconclusive", "not_run")
PASS_RULES = ("any", "all")
PASS_RULE_INFO = {
    "any": "at least one certificate passing with a recorded witness is sufficient (Hodge-Dual-Sieve default)",
    "all": "every certificate must pass with a recorded witness",
}
LEAN_STATUSES = ("none", "skeleton", "unproved", "kernel_checked")
PROVED_CLAIM_LEVELS = ("formally_verified", "proved")
CLAIM_LEVELS = ("none", "empirical_witness", "audit_verified") + PROVED_CLAIM_LEVELS

CLASSIFICATIONS = (
    "VERIFIED_FORMAL",
    "VERIFIED_AUDIT",
    "EMPIRICAL_WITNESS_ONLY",
    "FALSIFIED",
    "RESIDUAL_SCAFFOLD",
    "RESIDUAL_OPEN",
    "CONTRADICTION_CONFLICT",
)
EXIT_BY_CLASSIFICATION = {
    "VERIFIED_FORMAL": 0,
    "VERIFIED_AUDIT": 0,
    "EMPIRICAL_WITNESS_ONLY": 0,
    "FALSIFIED": 0,
    "RESIDUAL_SCAFFOLD": 1,
    "RESIDUAL_OPEN": 1,
    "CONTRADICTION_CONFLICT": 1,
}

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")

# Checks mirrored from BenFrohman/Hodge-Dual-Sieve (paper/dual_sieve_hodge.tex).
HODGE_CERTIFICATES = (
    ("certificate_I_locality_pruning", "Certificate I: locality pruning (support constraints)"),
    ("certificate_II_finite_order_return", "Certificate II: finite-order return (discrete monodromy of finite order)"),
    ("certificate_III_coarse_graining", "Certificate III: coarse-graining projection (stated for K3^[2]-type hyperkahler fourfolds)"),
)

STARTER_CASE = {
    "schema": CASE_SCHEMA,
    "case_id": "hodge-residual-class-starter",
    "title": "Residual Hodge class: dual-sieve starter case",
    "domain": "hodge_residual_classes",
    "candidate": {
        "id": "alpha",
        "statement": "The residual class alpha in R^p(X) is algebraic.",
        "kind": "residual_hodge_class",
    },
    "sieve_a": {
        "name": "Sieve A: constructive certificates (sufficient conditions for algebraicity)",
        "pass_rule": "any",
        "checks": [
            {
                "id": cid,
                "description": desc,
                "required": True,
                "status": "not_run",
                "witness": None,
                "evidence": [],
            }
            for cid, desc in HODGE_CERTIFICATES
        ],
    },
    "sieve_b": {
        "name": "Sieve B: obstruction / falsification search on the irreducible remainder F(X)",
        "restricted_to_remainder": True,
        "checks": [
            {
                "id": "obstruction_search_remainder",
                "description": "Non-constructive obstruction or counterexample search restricted to F(X)",
                "status": "not_run",
                "verified": False,
                "evidence": [],
            }
        ],
    },
    "formal": {
        "lean_status": "skeleton",
        "lean_repo": "https://github.com/BenFrohman/Hodge-Dual-Sieve",
        "lean_commit": None,
        "build_evidence": None,
        "semantics_lock": False,
        "correspondence_verified": False,
        "axiom_audit_passed": False,
        "sorry_free": False,
        "claimed_level": "none",
    },
    "provenance": {
        "source": "BenFrohman/Hodge-Dual-Sieve paper/dual_sieve_hodge.tex",
        "notes": "HodgeDualSieve.lean is a placeholder skeleton; the certificates are not formalized there.",
    },
}


class InputError(Exception):
    """Unreadable or malformed input."""


# ---------------------------------------------------------------- utilities

def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_of(obj):
    return hashlib.sha256(canonical_json(obj).encode("ascii")).hexdigest()


def load_json(path):
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise InputError("file not found: " + p.name)
    except OSError as exc:
        raise InputError("cannot read " + p.name + ": " + exc.strerror)
    except UnicodeDecodeError:
        raise InputError("not UTF-8 text: " + p.name)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise InputError("malformed JSON in " + p.name + ": line " + str(exc.lineno) + " column " + str(exc.colno))


def write_json(path, obj):
    p = Path(path)
    if p.parent and str(p.parent) not in ("", "."):
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def _is_str(v):
    return isinstance(v, str) and v.strip() != ""


def _check_keys(obj, allowed, required, where, errors):
    for k in required:
        if k not in obj:
            errors.append(where + ": missing required field '" + k + "'")
    for k in sorted(set(obj) - set(allowed)):
        errors.append(where + ": unknown field '" + str(k) + "'")


def _str_list(v):
    return isinstance(v, list) and all(_is_str(x) for x in v)


# ---------------------------------------------------------------- validation

CASE_KEYS = ("schema", "case_id", "title", "domain", "candidate", "sieve_a", "sieve_b", "formal", "provenance")
A_CHECK_KEYS = ("id", "description", "required", "status", "witness", "evidence")
B_CHECK_KEYS = ("id", "description", "status", "verified", "evidence")
FORMAL_KEYS = ("lean_status", "lean_repo", "lean_commit", "build_evidence", "semantics_lock",
               "correspondence_verified", "axiom_audit_passed", "sorry_free", "claimed_level")


def validate_case(case):
    """Return (errors, warnings). Errors make the case invalid."""
    errors, warnings = [], []
    if not isinstance(case, dict):
        return ["case: top level must be a JSON object"], warnings
    _check_keys(case, CASE_KEYS, ("schema", "case_id", "candidate", "sieve_a", "sieve_b", "formal"), "case", errors)
    if case.get("schema") != CASE_SCHEMA:
        errors.append("case: 'schema' must be '" + CASE_SCHEMA + "'")
    if "case_id" in case and not (isinstance(case["case_id"], str) and ID_RE.match(case["case_id"])):
        errors.append("case: 'case_id' must match " + ID_RE.pattern)
    for k in ("title", "domain"):
        if k in case and not _is_str(case[k]):
            errors.append("case: '" + k + "' must be a non-empty string")

    cand = case.get("candidate")
    if "candidate" in case:
        if not isinstance(cand, dict):
            errors.append("candidate: must be an object")
        else:
            _check_keys(cand, ("id", "statement", "kind"), ("id", "statement"), "candidate", errors)
            if "id" in cand and not (isinstance(cand["id"], str) and ID_RE.match(cand["id"])):
                errors.append("candidate: 'id' must match " + ID_RE.pattern)
            for k in ("statement", "kind"):
                if k in cand and not _is_str(cand[k]):
                    errors.append("candidate: '" + k + "' must be a non-empty string")

    seen_ids = set()
    a = case.get("sieve_a")
    if "sieve_a" in case:
        if not isinstance(a, dict):
            errors.append("sieve_a: must be an object")
        else:
            _check_keys(a, ("name", "pass_rule", "checks"), ("pass_rule", "checks"), "sieve_a", errors)
            if "name" in a and not _is_str(a["name"]):
                errors.append("sieve_a: 'name' must be a non-empty string")
            if "pass_rule" in a and a["pass_rule"] not in PASS_RULES:
                errors.append("sieve_a: 'pass_rule' must be one of " + ", ".join(PASS_RULES))
            checks = a.get("checks")
            if "checks" in a:
                if not isinstance(checks, list) or not checks:
                    errors.append("sieve_a: 'checks' must be a non-empty list")
                else:
                    for i, c in enumerate(checks):
                        w = "sieve_a.checks[" + str(i) + "]"
                        if not isinstance(c, dict):
                            errors.append(w + ": must be an object")
                            continue
                        _check_keys(c, A_CHECK_KEYS, ("id", "status", "witness", "evidence"), w, errors)
                        _check_id(c, w, seen_ids, errors)
                        if "description" in c and not _is_str(c["description"]):
                            errors.append(w + ": 'description' must be a non-empty string")
                        if "required" in c and not isinstance(c["required"], bool):
                            errors.append(w + ": 'required' must be true or false")
                        if "status" in c and c["status"] not in SIEVE_A_STATUSES:
                            errors.append(w + ": 'status' must be one of " + ", ".join(SIEVE_A_STATUSES))
                        if "witness" in c and not (c["witness"] is None or _is_str(c["witness"])):
                            errors.append(w + ": 'witness' must be null or a non-empty string")
                        if "evidence" in c and not _str_list(c["evidence"]):
                            errors.append(w + ": 'evidence' must be a list of non-empty strings")
                        if c.get("status") == "pass" and c.get("witness") is None:
                            warnings.append(w + ": status 'pass' without a recorded witness does not count as a constructive pass")
                        if c.get("status") in ("pass", "fail") and c.get("evidence") == []:
                            warnings.append(w + ": status '" + str(c.get("status")) + "' recorded with no evidence reference")

    b = case.get("sieve_b")
    if "sieve_b" in case:
        if not isinstance(b, dict):
            errors.append("sieve_b: must be an object")
        else:
            _check_keys(b, ("name", "restricted_to_remainder", "checks"), ("checks",), "sieve_b", errors)
            if "name" in b and not _is_str(b["name"]):
                errors.append("sieve_b: 'name' must be a non-empty string")
            if "restricted_to_remainder" in b and not isinstance(b["restricted_to_remainder"], bool):
                errors.append("sieve_b: 'restricted_to_remainder' must be true or false")
            checks = b.get("checks")
            if "checks" in b:
                if not isinstance(checks, list):
                    errors.append("sieve_b: 'checks' must be a list")
                else:
                    for i, c in enumerate(checks):
                        w = "sieve_b.checks[" + str(i) + "]"
                        if not isinstance(c, dict):
                            errors.append(w + ": must be an object")
                            continue
                        _check_keys(c, B_CHECK_KEYS, ("id", "status", "verified", "evidence"), w, errors)
                        _check_id(c, w, seen_ids, errors)
                        if "description" in c and not _is_str(c["description"]):
                            errors.append(w + ": 'description' must be a non-empty string")
                        if "status" in c and c["status"] not in SIEVE_B_STATUSES:
                            errors.append(w + ": 'status' must be one of " + ", ".join(SIEVE_B_STATUSES))
                        if "verified" in c and not isinstance(c["verified"], bool):
                            errors.append(w + ": 'verified' must be true or false")
                        if "evidence" in c and not _str_list(c["evidence"]):
                            errors.append(w + ": 'evidence' must be a list of non-empty strings")
                        if c.get("verified") is True and c.get("status") != "obstruction_found":
                            errors.append(w + ": 'verified' can be true only when status is 'obstruction_found'")
                        if c.get("status") == "obstruction_found" and c.get("verified") is not True:
                            warnings.append(w + ": obstruction reported but not verified; it does not falsify")
                        if c.get("status") == "obstruction_found" and c.get("verified") is True and c.get("evidence") == []:
                            warnings.append(w + ": verified obstruction recorded with no evidence reference")

    f = case.get("formal")
    if "formal" in case:
        if not isinstance(f, dict):
            errors.append("formal: must be an object")
        else:
            _check_keys(f, FORMAL_KEYS, ("lean_status", "claimed_level"), "formal", errors)
            if "lean_status" in f and f["lean_status"] not in LEAN_STATUSES:
                errors.append("formal: 'lean_status' must be one of " + ", ".join(LEAN_STATUSES))
            if "claimed_level" in f and f["claimed_level"] not in CLAIM_LEVELS:
                errors.append("formal: 'claimed_level' must be one of " + ", ".join(CLAIM_LEVELS))
            for k in ("semantics_lock", "correspondence_verified", "axiom_audit_passed", "sorry_free"):
                if k in f and not isinstance(f[k], bool):
                    errors.append("formal: '" + k + "' must be true or false")
            if "lean_repo" in f and not (f["lean_repo"] is None or _is_str(f["lean_repo"])):
                errors.append("formal: 'lean_repo' must be null or a non-empty string")
            if "lean_commit" in f and not (f["lean_commit"] is None or (isinstance(f["lean_commit"], str) and COMMIT_RE.match(f["lean_commit"]))):
                errors.append("formal: 'lean_commit' must be null or a 7-40 character lowercase hex commit")
            be = f.get("build_evidence")
            if "build_evidence" in f and be is not None:
                if not isinstance(be, dict):
                    errors.append("formal.build_evidence: must be null or an object")
                else:
                    _check_keys(be, ("kind", "reference", "sha256"), ("kind", "reference"), "formal.build_evidence", errors)
                    if "kind" in be and be["kind"] not in ("ci_run", "local_kernel_build"):
                        errors.append("formal.build_evidence: 'kind' must be 'ci_run' or 'local_kernel_build'")
                    if "reference" in be and not _is_str(be["reference"]):
                        errors.append("formal.build_evidence: 'reference' must be a non-empty string")
                    if "sha256" in be and not (isinstance(be["sha256"], str) and SHA256_RE.match(be["sha256"])):
                        errors.append("formal.build_evidence: 'sha256' must be 64 lowercase hex characters")
            if f.get("lean_status") == "none":
                for k in ("semantics_lock", "correspondence_verified", "axiom_audit_passed", "sorry_free"):
                    if f.get(k) is True:
                        warnings.append("formal: '" + k + "' is true but lean_status is 'none'; it is ignored")

    prov = case.get("provenance")
    if "provenance" in case:
        if not isinstance(prov, dict):
            errors.append("provenance: must be an object")
        else:
            _check_keys(prov, ("source", "notes"), (), "provenance", errors)
            for k in ("source", "notes"):
                if k in prov and not _is_str(prov[k]):
                    errors.append("provenance: '" + k + "' must be a non-empty string")
    return errors, warnings


def _check_id(c, w, seen_ids, errors):
    if "id" not in c:
        return
    cid = c["id"]
    if not (isinstance(cid, str) and ID_RE.match(cid)):
        errors.append(w + ": 'id' must match " + ID_RE.pattern)
        return
    if cid in seen_ids:
        errors.append(w + ": duplicate check id '" + cid + "'")
    seen_ids.add(cid)


# ---------------------------------------------------------------- formal gate

def formal_gate(f):
    """Return (gate, reasons). gate is FORMAL_OK, SCAFFOLD_ONLY, UNPROVED, or NOT_FORMALIZED."""
    status = f.get("lean_status")
    if status == "skeleton":
        return "SCAFFOLD_ONLY", ["lean_status is 'skeleton': placeholder definitions carry no proof content"]
    if status == "unproved":
        return "UNPROVED", ["lean_status is 'unproved': no completed kernel-checked proof is recorded"]
    if status == "none":
        return "NOT_FORMALIZED", ["lean_status is 'none': no formal development is attached"]
    reasons = []
    if f.get("semantics_lock") is not True:
        reasons.append("no Semantics.lean / Truth Gate lock recorded (semantics_lock is not true)")
    if f.get("correspondence_verified") is not True:
        reasons.append("intended correspondence between the Lean statement and the claim is not verified")
    if f.get("axiom_audit_passed") is not True:
        reasons.append("axiom audit not recorded as passed")
    if f.get("sorry_free") is not True:
        reasons.append("sorry-free build not recorded")
    if not isinstance(f.get("build_evidence"), dict):
        reasons.append("no kernel build evidence (CI run or local kernel build) recorded")
    if reasons:
        return "UNPROVED", ["lean_status is 'kernel_checked' but the formal gate is incomplete"] + reasons
    return "FORMAL_OK", ["kernel-checked build with semantics lock, verified correspondence, axiom audit, and sorry-free scan"]


# ---------------------------------------------------------------- classify

def _sieve_a(a):
    rule = a["pass_rule"]
    rows, passing, failing, pending, witnessless = [], [], [], [], []
    required = [c for c in a["checks"] if c.get("required", True)]
    pool = a["checks"] if rule == "any" else required
    for c in a["checks"]:
        counted = c in pool
        st = c["status"]
        has_w = c.get("witness") is not None
        rows.append({"id": c["id"], "status": st, "required": c.get("required", True),
                     "witness_recorded": has_w, "counted": counted})
        if not counted:
            continue
        if st == "pass" and has_w:
            passing.append(c["id"])
        elif st == "pass":
            witnessless.append(c["id"])
            pending.append(c["id"])
        elif st == "fail":
            failing.append(c["id"])
        else:
            pending.append(c["id"])
    if rule == "any":
        passed = len(passing) > 0
    else:
        passed = len(pool) > 0 and len(passing) == len(pool)
    return {
        "pass_rule": rule,
        "passed": passed,
        "passing_checks": passing,
        "failing_checks": failing,
        "pending_checks": pending,
        "pass_without_witness": witnessless,
        "checks": rows,
    }


def _sieve_b(b):
    rows, verified, unverified, cleared, pending = [], [], [], [], []
    for c in b["checks"]:
        st = c["status"]
        v = c.get("verified") is True
        rows.append({"id": c["id"], "status": st, "verified": v})
        if st == "obstruction_found" and v:
            verified.append(c["id"])
        elif st == "obstruction_found":
            unverified.append(c["id"])
        elif st == "no_obstruction":
            cleared.append(c["id"])
        else:
            pending.append(c["id"])
    if verified:
        outcome = "obstruction_verified"
    elif cleared and not unverified and not pending:
        outcome = "cleared"
    else:
        outcome = "inconclusive"
    return {
        "outcome": outcome,
        "verified_obstructions": verified,
        "unverified_obstructions": unverified,
        "cleared_checks": cleared,
        "pending_checks": pending,
        "restricted_to_remainder": b.get("restricted_to_remainder"),
        "checks": rows,
    }


def classify_case(case):
    """Classify a schema-valid case. Returns the report dict including its receipt."""
    a = _sieve_a(case["sieve_a"])
    b = _sieve_b(case["sieve_b"])
    f = case["formal"]
    gate, gate_reasons = formal_gate(f)
    claimed = f.get("claimed_level")
    warnings, findings, probes = [], [], []

    for cid in a["pass_without_witness"]:
        warnings.append("Sieve A check '" + cid + "' is marked pass but records no witness; not counted.")
    for cid in b["unverified_obstructions"]:
        warnings.append("Sieve B check '" + cid + "' reports an obstruction that is not verified; not counted as falsifying.")
    if b["restricted_to_remainder"] is False and a["passed"]:
        warnings.append("Sieve B is not restricted to the irreducible remainder (restricted_to_remainder is false).")

    overclaim = False
    if claimed in PROVED_CLAIM_LEVELS and gate != "FORMAL_OK":
        overclaim = True
        findings.append({
            "code": "FORMAL_OVERCLAIM",
            "detail": "claimed_level '" + claimed + "' but the formal gate reports " + gate + ".",
        })

    a_pass, b_obs = a["passed"], b["outcome"] == "obstruction_verified"
    if a_pass and b_obs:
        classification = "CONTRADICTION_CONFLICT"
        findings.append({
            "code": "CONTRADICTION_CONFLICT",
            "detail": "Sieve A records a constructive witness (" + ", ".join(a["passing_checks"]) +
                      ") while Sieve B records a verified obstruction (" + ", ".join(b["verified_obstructions"]) +
                      "). At least one record is wrong; resolve before any verdict.",
        })
        probes += [
            "Re-check the Sieve A witness: is it explicit, finite, and sufficient for the claim as stated?",
            "Re-check the Sieve B obstruction: is it verified, and does it apply to this exact candidate?",
            "Confirm both sieves evaluate the same statement under the same hypotheses and scope.",
        ]
    elif b_obs:
        classification = "FALSIFIED"
        findings.append({
            "code": "VERIFIED_OBSTRUCTION",
            "detail": "Sieve B verified obstruction: " + ", ".join(b["verified_obstructions"]) + ".",
        })
        if claimed in PROVED_CLAIM_LEVELS or claimed in ("empirical_witness", "audit_verified"):
            findings.append({
                "code": "CLAIM_CONTRADICTED",
                "detail": "claimed_level '" + claimed + "' is contradicted by the verified obstruction.",
            })
    elif a_pass:
        if overclaim:
            classification = "RESIDUAL_SCAFFOLD"
            warnings.append("Constructive witness recorded, but a formal proof is claimed without a completed formal gate; capped at RESIDUAL_SCAFFOLD.")
            probes.append("Route the Lean development to the build/CI owner; record kernel build evidence, the axiom audit, the sorry-free scan, and the Semantics.lean correspondence before any formal claim.")
        elif gate == "FORMAL_OK":
            classification = "VERIFIED_FORMAL"
        elif gate == "NOT_FORMALIZED":
            classification = "VERIFIED_AUDIT"
        else:
            classification = "EMPIRICAL_WITNESS_ONLY"
            warnings.append("Constructive witness recorded, but the formal gate reports " + gate +
                            "; this is a witness-level verification, not a formal proof.")
    else:
        classification = "RESIDUAL_OPEN"
        if overclaim:
            warnings.append("A formal proof is claimed without a completed formal gate, and neither sieve closes the case.")

    if classification in ("RESIDUAL_OPEN", "RESIDUAL_SCAFFOLD") or (classification == "EMPIRICAL_WITNESS_ONLY"):
        if not a_pass:
            todo = [c for c in a["pending_checks"]]
            if todo:
                probes.append("Run or complete Sieve A checks: " + ", ".join(todo) + ".")
            if a["failing_checks"] and not todo:
                probes.append("Every counted Sieve A check failed; the candidate lies in the irreducible remainder.")
            if a["pass_rule"] == "all" and not [c for c in case["sieve_a"]["checks"] if c.get("required", True)]:
                probes.append("pass_rule 'all' has no required checks; mark the intended certificates required.")
        if b["outcome"] == "inconclusive" and (not a_pass or a["failing_checks"] or a["pending_checks"]):
            probes.append("Target Sieve B obstruction search at the irreducible remainder (candidates no Sieve A certificate accepts).")
        if b["unverified_obstructions"]:
            probes.append("Independently verify or reject the unverified obstruction(s): " + ", ".join(b["unverified_obstructions"]) + ".")
        if gate in ("SCAFFOLD_ONLY", "UNPROVED"):
            probes.append("Formal gate is " + gate + ": do not describe the claim as formally proved.")

    report = {
        "schema": REPORT_SCHEMA,
        "tool": TOOL,
        "tool_version": VERSION,
        "case_id": case["case_id"],
        "case_sha256": sha256_of(case),
        "candidate": {"id": case["candidate"]["id"], "statement": case["candidate"]["statement"]},
        "classification": classification,
        "sieve_a": a,
        "sieve_b": b,
        "formal": {
            "lean_status": f.get("lean_status"),
            "gate": gate,
            "gate_reasons": gate_reasons,
            "claimed_level": claimed,
            "overclaim": overclaim,
        },
        "findings": findings,
        "warnings": warnings,
        "next_probes": probes,
    }
    report["receipt"] = make_receipt(report)
    return report


def make_receipt(report):
    payload = {k: v for k, v in report.items() if k != "receipt"}
    return {"schema": RECEIPT_SCHEMA, "algorithm": "sha256", "sha256": sha256_of(payload)}


def verify_receipt(report):
    """Return (ok, message)."""
    if not isinstance(report, dict):
        return False, "report must be a JSON object"
    if report.get("schema") != REPORT_SCHEMA:
        return False, "not a " + REPORT_SCHEMA + " report"
    rec = report.get("receipt")
    if not isinstance(rec, dict) or not isinstance(rec.get("sha256"), str):
        return False, "report has no receipt"
    expected = make_receipt(report)["sha256"]
    if rec.get("algorithm") != "sha256" or rec.get("schema") != RECEIPT_SCHEMA:
        return False, "receipt algorithm or schema mismatch"
    if rec["sha256"] != expected:
        return False, "receipt mismatch: report content does not match its SHA-256 receipt"
    return True, "receipt verified: " + expected


# ---------------------------------------------------------------- output

def render_report(r):
    lines = []
    lines.append("GBS Playbook 09 // Sven - Dual-Sieve Gate")
    lines.append("Case: " + r["case_id"] + "  Candidate: " + r["candidate"]["id"])
    lines.append("Statement: " + r["candidate"]["statement"])
    a, b, f = r["sieve_a"], r["sieve_b"], r["formal"]
    lines.append("Sieve A (constructive, pass_rule=" + a["pass_rule"] + "): " + ("PASS" if a["passed"] else "NOT PASSED") +
                 "  passing=[" + ", ".join(a["passing_checks"]) + "] failing=[" + ", ".join(a["failing_checks"]) +
                 "] pending=[" + ", ".join(a["pending_checks"]) + "]")
    lines.append("Sieve B (falsification): " + b["outcome"].upper() +
                 "  verified_obstructions=[" + ", ".join(b["verified_obstructions"]) +
                 "] unverified=[" + ", ".join(b["unverified_obstructions"]) + "]")
    lines.append("Formal gate: " + f["gate"] + " (lean_status=" + str(f["lean_status"]) + ", claimed_level=" + str(f["claimed_level"]) + ")")
    for reason in f["gate_reasons"]:
        lines.append("  - " + reason)
    lines.append("CLASSIFICATION: " + r["classification"])
    for x in r["findings"]:
        lines.append("  ! " + x["code"] + ": " + x["detail"])
    for x in r["warnings"]:
        lines.append("  ~ WARNING: " + x)
    if r["next_probes"]:
        lines.append("Next probes:")
        for p in r["next_probes"]:
            lines.append("  -> " + p)
    lines.append("Receipt (sha256): " + r["receipt"]["sha256"])
    return "\n".join(lines)


def _emit(text, output):
    if output:
        p = Path(output)
        if p.parent and str(p.parent) not in ("", "."):
            p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


# ---------------------------------------------------------------- commands

def cmd_init(args):
    p = Path(args.case)
    if p.exists() and not args.force:
        print("refusing to overwrite existing file (use --force): " + p.name, file=sys.stderr)
        return 2
    write_json(p, copy.deepcopy(STARTER_CASE))
    print("wrote starter dual-sieve case: " + p.name)
    return 0


def cmd_validate(args):
    try:
        case = load_json(args.case)
    except InputError as exc:
        print("input error: " + str(exc), file=sys.stderr)
        return 2
    errors, warnings = validate_case(case)
    result = {
        "schema": "gbs.dual-sieve-validation.v1",
        "tool": TOOL,
        "tool_version": VERSION,
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }
    if args.json:
        _emit(json.dumps(result, indent=2, sort_keys=True), args.output)
    else:
        lines = ["VALID" if not errors else "INVALID"]
        lines += ["  - ERROR: " + e for e in errors]
        lines += ["  ~ WARNING: " + w for w in warnings]
        _emit("\n".join(lines), args.output)
    return 0 if not errors else 1


def cmd_classify(args):
    try:
        case = load_json(args.case)
    except InputError as exc:
        print("input error: " + str(exc), file=sys.stderr)
        return 2
    errors, _ = validate_case(case)
    if errors:
        print("input error: case failed schema validation", file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        return 2
    report = classify_case(case)
    if args.json:
        _emit(json.dumps(report, indent=2, sort_keys=True), args.output)
    else:
        _emit(render_report(report), args.output)
    return EXIT_BY_CLASSIFICATION[report["classification"]]


def cmd_verify_receipt(args):
    try:
        report = load_json(args.report)
    except InputError as exc:
        print("input error: " + str(exc), file=sys.stderr)
        return 2
    ok, msg = verify_receipt(report)
    print(("OK: " if ok else "FAIL: ") + msg)
    return 0 if ok else 1


def build_parser():
    p = argparse.ArgumentParser(
        prog="dual_sieve_gate.py",
        description="GBS Playbook 09 // Sven: deterministic dual-sieve verification and falsification gate.",
    )
    sub = p.add_subparsers(dest="command")
    i = sub.add_parser("init", help="write a starter dual-sieve candidate case manifest")
    i.add_argument("case")
    i.add_argument("--force", action="store_true", help="overwrite an existing file")
    i.set_defaults(func=cmd_init)
    v = sub.add_parser("validate", help="validate a candidate case manifest")
    v.add_argument("case")
    v.add_argument("--json", action="store_true", help="emit JSON")
    v.add_argument("--output", help="write output to FILE instead of stdout")
    v.set_defaults(func=cmd_validate)
    c = sub.add_parser("classify", help="run the dual-sieve decision matrix")
    c.add_argument("case")
    c.add_argument("--json", action="store_true", help="emit the JSON report with its receipt")
    c.add_argument("--output", help="write output to FILE instead of stdout")
    c.set_defaults(func=cmd_classify)
    r = sub.add_parser("verify-receipt", help="recompute and check a JSON report's SHA-256 receipt")
    r.add_argument("report")
    r.set_defaults(func=cmd_verify_receipt)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
