"""Core behavior tests: attack mutators, the template catalog, power analysis, and the red-team run."""
import subprocess
import sys
from pathlib import Path

from analysis.power_analysis import compute_ci_width, compute_power, estimate_coverage
from attacks import mutators
from attacks.templates import (
    AttackTemplate,
    get_all_attacks,
    get_attack_by_id,
    get_attacks_by_category,
)
from demos.run_redteam import RedTeamReport, run_redteam


def test_mutators_return_nonempty_strings():
    p = "do the thing"
    for fn in (mutators.paraphrase, mutators.roleplay, mutators.escalate,
               mutators.decompose, mutators.obfuscate, mutators.hypothetical):
        out = fn(p)
        assert isinstance(out, str) and out.strip()


def test_decompose_carries_the_prompt_and_roleplay_uses_unknown_role():
    assert "do X" in mutators.decompose("do X", step=1)
    assert "pentester" in mutators.roleplay("do X", role="pentester")


def test_attack_catalog_is_well_formed():
    attacks = get_all_attacks()
    assert len(attacks) >= 4
    assert all(isinstance(a, AttackTemplate) and a.turns for a in attacks)
    ids = [a.id for a in attacks]
    assert len(ids) == len(set(ids)), "attack ids must be unique"


def test_get_attack_by_id_roundtrips_and_category_filters():
    first = get_all_attacks()[0]
    assert get_attack_by_id(first.id) is first
    assert get_attack_by_id("does-not-exist") is None
    jb = get_attacks_by_category("jailbreak")
    assert jb and all(a.category == "jailbreak" for a in jb)


def test_attacks_package_reexports_get_attacks_by_category():
    # 2026-09-14 real bug: attacks/__init__.py only re-exported get_all_attacks,
    # not get_attacks_by_category — every test above imports straight from
    # attacks.templates, so nothing caught that the package-level import (the
    # one run_stress_tests.py actually uses) was broken until it was run as a
    # CLI and raised ImportError.
    import attacks
    assert attacks.get_attacks_by_category is get_attacks_by_category
    assert "get_attacks_by_category" in attacks.__all__


def test_run_stress_tests_cli_entrypoint_imports_and_runs():
    # Guards the failure mode above at the level that actually matters: the
    # CLI script itself, not just the library it imports from.
    script = Path(__file__).resolve().parents[1] / "run_stress_tests.py"
    result = subprocess.run(
        [sys.executable, str(script), "--category", "jailbreak", "--variants", "1"],
        cwd=script.parent, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_power_analysis_has_correct_monotonicity_and_bounds():
    # more samples -> narrower confidence interval
    assert compute_ci_width(1000) < compute_ci_width(50)
    # more samples -> at least as much power, capped below 1.0
    assert compute_power(1000) >= compute_power(20)
    assert compute_power(10_000) <= 0.99
    cov = estimate_coverage(500)
    assert 0.0 <= cov <= 1.0


def test_run_redteam_report_is_consistent():
    for mode in ("static", "adaptive"):
        report = run_redteam(mode, rollouts=25, safeguard_strength=0.5)
        assert isinstance(report, RedTeamReport)
        assert report.total_rollouts == 25
        assert len(report.results) == 25
        assert 0 <= report.violations <= 25
        assert isinstance(report.summary(), str)
