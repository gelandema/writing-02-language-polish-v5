#!/usr/bin/env python3
"""Real CLI self-tests for the post-write polishing workflow (synthetic data)."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / "audit_polish.py"
HARBOR = ROOT / "harbor_case.py"
EXAMPLE = ROOT / "example"
REPORT = ROOT / "selftest_report.json"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cli(script, arguments):
    completed = subprocess.run(
        [sys.executable, str(script)] + [str(item) for item in arguments],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    stdout, stderr = completed.stdout.strip(), completed.stderr.strip()
    # Reports are portable resources: do not retain temporary or author paths.
    for item in arguments:
        value = str(item)
        if "\\" in value or "/" in value:
            escaped = value.replace("\\", "\\\\")
            stdout, stderr = stdout.replace(value, "<path>"), stderr.replace(value, "<path>")
            stdout, stderr = stdout.replace(escaped, "<path>"), stderr.replace(escaped, "<path>")
    stdout, stderr = stdout.replace(str(ROOT), "<skill>"), stderr.replace(str(ROOT), "<skill>")
    root_escaped = str(ROOT).replace("\\", "\\\\")
    stdout, stderr = stdout.replace(root_escaped, "<skill>"), stderr.replace(root_escaped, "<skill>")
    return {"returncode": completed.returncode, "stdout": stdout, "stderr": stderr}


def fill_example_reasons(path):
    ledger = load(path)
    changed = 0
    for entry in ledger["entries"]:
        if entry["original"] == entry["revised"]:
            continue
        changed += 1
        entry["type"] = ["grammar", "terminology"]
        entry["reason"] = (
            "Plural samples requires were, the singular count noun model requires the article a, "
            "and neural network model is the declared canonical term; no claim or data were changed."
        )
        entry["status"] = "explained"
    save(path, ledger)
    return changed


def positive_complete(root):
    """Main artifacts exist before either audit; second pass has no findings."""
    for name in ("source.md", "polished.md", "glossary.json", "bilingual.json"):
        (root / name).write_text((EXAMPLE / name).read_text(encoding="utf-8"), encoding="utf-8")
    save(root / "result.json", {"case_id": "synthetic-positive", "status": "draft"})
    before = digest(root / "polished.md")
    args = [
        "--source", root / "source.md", "--polished", root / "polished.md",
        "--out-dir", root, "--glossary-required", "--bilingual-required",
    ]
    first = cli(AUDIT, args)
    assert first["returncode"] == 0, first
    assert (root / "edits.draft.json").is_file() and (root / "edits.json").is_file()
    first_report = load(root / "audit_report.json")
    assert any(issue["type"] == "specific_reason_required" for issue in first_report["issues"])
    assert digest(root / "polished.md") == before
    assert fill_example_reasons(root / "edits.json") == 1
    second = cli(AUDIT, args)
    assert second["returncode"] == 0, second
    final = load(root / "audit_report.json")
    assert final["status"] == "mechanical_checks_completed", final["issues"]
    assert final["issue_count"] == 0, final["issues"]
    assert final["checks"]["structure"]["changed_pair_count"] == 1
    assert final["checks"]["bilingual"]["entry_count"] == 4
    assert digest(root / "polished.md") == before
    return {
        "first_pass_expected_reason_flags": True,
        "second_pass_status": final["status"],
        "changed_pairs": final["checks"]["structure"]["changed_pair_count"],
        "bilingual_entries": final["checks"]["bilingual"]["entry_count"],
        "main_artifact_unchanged": True,
        "cli": [first, second],
    }


def negative_findings_do_not_block(root):
    source = """# Synthetic results

Magnetic resonance imaging (MRI) was used. The samples was analyzed with neural net model. Each samples received 5 mg of reagent. The results suggest that the model may improve accuracy from 82.1% to 84.0% [1].

A separate synthetic limitation was retained.
"""
    polished = """MRI was used before magnetic resonance imaging (MRI) acquisition. The samples were analyzed with a neural net model. Each sample received 5 kg of reagent. The results prove that the model will improve accuracy from 82.1% to 90.0% [2].
"""
    (root / "source.md").write_text(source, encoding="utf-8")
    (root / "polished.md").write_text(polished, encoding="utf-8")
    save(root / "result.json", {"case_id": "synthetic-negative", "status": "draft"})
    save(root / "glossary.json", {"entries": [{"term_id": "t001", "canonical": "neural network model", "aliases": ["neural net model"]}]})
    polished_before, result_before = digest(root / "polished.md"), digest(root / "result.json")
    result = cli(AUDIT, ["--source", root / "source.md", "--polished", root / "polished.md", "--out-dir", root, "--glossary-required"])
    assert result["returncode"] == 0, result
    report = load(root / "audit_report.json")
    issue_types = Counter(issue["type"] for issue in report["issues"])
    expected = {
        "specific_reason_required", "nonpreferred_alias_remaining", "used_before_definition",
        "source_heading_not_exactly_preserved", "source_sentence_missing_from_polished",
        "content_deleted_review", "protected_tokens_changed",
    }
    assert expected <= set(issue_types), {"missing": sorted(expected - set(issue_types)), "issues": report["issues"]}
    protected = report["checks"]["ledger"]["protected_pairs"]
    protected_text = json.dumps(protected, ensure_ascii=False)
    for evidence in ("5 mg", "5 kg", "84.0%", "90.0%", "[1]", "[2]", "may", "suggest"):
        assert evidence in protected_text, (evidence, protected)
    assert digest(root / "polished.md") == polished_before
    assert digest(root / "result.json") == result_before
    return {
        "status": report["status"], "expected_issue_types": sorted(expected),
        "issue_count": report["issue_count"], "protected_pairs": len(protected),
        "main_artifacts_preserved": True, "cli": result,
    }


def negative_bilingual_required(root):
    (root / "source.md").write_text("Synthetic sentence.", encoding="utf-8")
    (root / "polished.md").write_text("Synthetic sentence.", encoding="utf-8")
    save(root / "result.json", {"case_id": "synthetic-bilingual-negative", "status": "draft"})
    result = cli(AUDIT, ["--source", root / "source.md", "--polished", root / "polished.md", "--out-dir", root, "--bilingual-required"])
    assert result["returncode"] == 0, result
    report = load(root / "audit_report.json")
    assert any(issue["type"] == "bilingual_required_but_missing" for issue in report["issues"])
    return {"status": report["status"], "missing_bilingual_detected": True, "cli": result}


def positive_unchanged(root):
    (root / "source.md").write_text("Synthetic unchanged sentence.", encoding="utf-8")
    (root / "polished.md").write_text("Synthetic unchanged sentence.", encoding="utf-8")
    save(root / "result.json", {"case_id": "synthetic-unchanged", "status": "draft"})
    result = cli(AUDIT, ["--source", root / "source.md", "--polished", root / "polished.md", "--out-dir", root])
    assert result["returncode"] == 0, result
    report = load(root / "audit_report.json")
    assert report["issue_count"] == 0, report["issues"]
    ledger = load(root / "edits.json")
    assert ledger["entries"][0]["type"] == "unchanged"
    return {"status": report["status"], "unchanged_ledger_supported": True, "cli": result}


def harbor_adapter_contract():
    # The bundled adapter's own test performs real inspect/finalize calls, a
    # positive artifact binding and negative null/partial plus ID mismatch checks.
    result = cli(HARBOR, ["selftest"])
    assert result["returncode"] == 0, result
    assert "SELFTEST PASS" in result["stdout"], result
    return {"adapter_selftest_passed": True, "cli": result}


def positive_harbor_roundtrip(root):
    input_dir, output_dir = root / "input", root / "output"
    input_dir.mkdir(); output_dir.mkdir()
    case = {
        "case_id": "synthetic-harbor-roundtrip",
        "output_contract": ["polished_text_path", "edits_path", "audit_report_path"],
    }
    save(input_dir / "case.json", case)
    (input_dir / "task.md").write_text("Polish this synthetic unchanged sentence.", encoding="utf-8")
    (root / "source.md").write_text("Synthetic unchanged sentence.", encoding="utf-8")
    (output_dir / "polished.md").write_text("Synthetic unchanged sentence.", encoding="utf-8")
    save(output_dir / "result.json", {
        "status": "complete", "polished_text_path": "polished.md",
        "edits_path": "edits.json", "audit_report_path": "audit_report.json",
    })
    inspected = cli(HARBOR, ["inspect", "--case", input_dir / "case.json", "--task", input_dir / "task.md", "--out", root / "context.json"])
    audited = cli(AUDIT, ["--source", root / "source.md", "--polished", output_dir / "polished.md", "--out-dir", output_dir])
    finalized = cli(HARBOR, ["finalize", "--case", input_dir / "case.json", "--task", input_dir / "task.md", "--output-dir", output_dir])
    assert inspected["returncode"] == audited["returncode"] == finalized["returncode"] == 0, [inspected, audited, finalized]
    result = load(output_dir / "result.json")
    assert result["case_id"] == case["case_id"] and result["contract_complete"] is True
    assert result["unresolved_contract_fields"] == []
    assert len(result["artifacts"]) >= 4
    return {"contract_complete": True, "artifact_count": len(result["artifacts"]), "cli": [inspected, audited, finalized]}


def main():
    tests = []
    functions = [
        ("positive_complete_two_pass", positive_complete),
        ("positive_unchanged", positive_unchanged),
        ("negative_preservation_terminology_abbreviation_deletion", negative_findings_do_not_block),
        ("negative_bilingual_required", negative_bilingual_required),
        ("positive_harbor_contract_roundtrip", positive_harbor_roundtrip),
        ("harbor_contract_positive_and_negative", lambda root: harbor_adapter_contract()),
    ]
    for name, function in functions:
        try:
            with tempfile.TemporaryDirectory(prefix="writing02_synthetic_") as directory:
                details = function(Path(directory))
            tests.append({"name": name, "synthetic": True, "passed": True, "details": details})
        except Exception as exc:  # Continue so the report exposes every failure.
            tests.append({"name": name, "synthetic": True, "passed": False, "error": "%s: %s" % (type(exc).__name__, str(exc))})
    report = {
        "synthetic": True,
        "test_framework": "Python stdlib; real subprocess CLI execution",
        "test_count": len(tests), "passed": sum(test["passed"] for test in tests),
        "failed": sum(not test["passed"] for test in tests),
        "overall_passed": all(test["passed"] for test in tests), "tests": tests,
        "scope": "Mechanical regression tests only; not benchmark scores or scientific/language-quality certification.",
    }
    save(REPORT, report)
    print(json.dumps({"overall_passed": report["overall_passed"], "passed": report["passed"], "failed": report["failed"], "report": str(REPORT)}, ensure_ascii=False))
    return 0 if report["overall_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
