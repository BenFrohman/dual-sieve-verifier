#!/usr/bin/env python3
"""Regenerate the GBS Playbook 09 example case manifests deterministically.

All examples are illustrative workflow fixtures for the dual-sieve gate. They do
not assert any mathematical result about Hodge classes.
"""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for cand in (HERE.parent / "scripts", HERE.parent.parent / "scripts"):
    if (cand / "dual_sieve_gate.py").is_file():
        sys.path.insert(0, str(cand))
        break
from dual_sieve_gate import STARTER_CASE  # noqa: E402

FIXTURE = "Illustrative workflow fixture only; asserts no mathematical result."
UPSTREAM = "BenFrohman/Hodge-Dual-Sieve paper/dual_sieve_hodge.tex"


def base(case_id, title, statement, kind="residual_hodge_class"):
    c = copy.deepcopy(STARTER_CASE)
    c["case_id"] = case_id
    c["title"] = title
    c["candidate"]["statement"] = statement
    c["candidate"]["kind"] = kind
    c["provenance"] = {"source": UPSTREAM, "notes": FIXTURE}
    return c


def a_check(case, cid, status, witness=None, evidence=()):
    for chk in case["sieve_a"]["checks"]:
        if chk["id"] == cid:
            chk["status"] = status
            chk["witness"] = witness
            chk["evidence"] = list(evidence)
            return
    raise KeyError(cid)


def b_check(case, status, verified=False, evidence=()):
    chk = case["sieve_b"]["checks"][0]
    chk["status"] = status
    chk["verified"] = verified
    chk["evidence"] = list(evidence)


def formal_ok(case, claimed):
    case["formal"].update({
        "lean_status": "kernel_checked",
        "lean_commit": "0123456789abcdef0123456789abcdef01234567",
        "build_evidence": {"kind": "ci_run", "reference": "example-ci-run-fixture", "sha256": "a" * 64},
        "semantics_lock": True,
        "correspondence_verified": True,
        "axiom_audit_passed": True,
        "sorry_free": True,
        "claimed_level": claimed,
    })


def examples():
    out = {}

    v = base("case-verified", "Formally gated constructive verification (fixture)",
             "Fixture claim: the candidate passes a sufficient constructive certificate and a complete formal gate.")
    a_check(v, "certificate_III_coarse_graining", "pass",
            "fixture witness: finite algebraic data (Y, Gamma, E, {q_j, P_j})",
            ["fixture: archived cycle witness record"])
    a_check(v, "certificate_I_locality_pruning", "fail", None, ["fixture: support constraint not met"])
    a_check(v, "certificate_II_finite_order_return", "inconclusive")
    b_check(v, "no_obstruction", False, ["fixture: remainder obstruction search found nothing"])
    formal_ok(v, "formally_verified")
    out["case_verified.json"] = v

    fz = base("case-falsified", "Verified obstruction on the irreducible remainder (fixture)",
              "Fixture claim: the candidate residual class is algebraic.")
    a_check(fz, "certificate_I_locality_pruning", "fail", None, ["fixture: support constraint not met"])
    a_check(fz, "certificate_II_finite_order_return", "fail", None, ["fixture: monodromy not finite order"])
    a_check(fz, "certificate_III_coarse_graining", "fail", None, ["fixture: no coarse-graining witness"])
    b_check(fz, "obstruction_found", True, ["fixture: independently checked obstruction record"])
    fz["formal"]["claimed_level"] = "none"
    out["case_falsified.json"] = fz

    ro = base("case-residual-open", "Neither sieve closes the case (fixture)",
              "Fixture claim: the candidate residual class is algebraic.")
    a_check(ro, "certificate_I_locality_pruning", "fail", None, ["fixture: support constraint not met"])
    a_check(ro, "certificate_II_finite_order_return", "inconclusive")
    a_check(ro, "certificate_III_coarse_graining", "not_run")
    b_check(ro, "obstruction_found", False, ["fixture: candidate obstruction awaiting independent check"])
    out["case_residual_open.json"] = ro

    so = base("case-scaffold-overclaim", "Witness recorded but formal proof claimed on a Lean skeleton (fixture)",
              "Fixture claim: the candidate passes a constructive certificate.")
    a_check(so, "certificate_III_coarse_graining", "pass",
            "fixture witness: finite algebraic data (Y, Gamma, E, {q_j, P_j})",
            ["fixture: archived cycle witness record"])
    b_check(so, "no_obstruction", False, ["fixture: remainder obstruction search found nothing"])
    so["formal"]["lean_status"] = "skeleton"
    so["formal"]["claimed_level"] = "formally_verified"
    so["provenance"]["notes"] = FIXTURE + " Models an overclaim against HodgeDualSieve.lean, which is a placeholder skeleton."
    out["case_scaffold_overclaim.json"] = so

    cf = base("case-sieve-conflict", "Constructive witness and verified obstruction at once (fixture)",
              "Fixture claim: the candidate residual class is algebraic.")
    a_check(cf, "certificate_II_finite_order_return", "pass",
            "fixture witness: finite-order monodromy return data",
            ["fixture: archived cycle witness record"])
    b_check(cf, "obstruction_found", True, ["fixture: obstruction record marked verified"])
    out["case_sieve_conflict.json"] = cf
    return out


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    target.mkdir(parents=True, exist_ok=True)
    for name, case in examples().items():
        (target / name).write_text(json.dumps(case, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    main()
