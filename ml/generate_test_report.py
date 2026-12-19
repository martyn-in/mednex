"""Generate a verified JSON report of real pytest results and test source code for the Admin dashboard.

Usage:
    python3 -m ml.generate_test_report
    python3 -m ml.generate_test_report --junit /path/to/junit.xml
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT_DIR / "tests"
OUT_PATH = ROOT_DIR / "rules" / "model_test_report.json"

SUITE_LABELS = {
    "test_ml_pipeline.py": ("ML Pipeline & Cost Matrix", "Dataset leakage guard, multilingual concepts, Bayes-optimal 20× under-triage selection, and scoring metrics."),
    "test_safety_engine.py": ("Deterministic Safety Rules", "Critical SpO2/BP/infant fever overrides, multilingual red flags, invalid units, abstention, and anti-diagnosis checks."),
    "test_voice_model.py": ("Voice Transcript Normalizer", "Fever/high-fever ASR correction model accuracy and preservation of unrelated symptoms and negations."),
    "test_vision_check.py": ("Visual Check Safety & Privacy", "RBAC, consent requirement, MIME/magic-byte validation, anti-diagnosis sanitizer, zero image persistence, and raise-only escalation."),
    "test_display_and_sla.py": ("Waiting TV & Wait-Time SLA", "Rubric target wait-times, zero-PII public display payload, and overdue breach filter."),
    "test_api_integration.py": ("End-to-End API & RBAC", "Full registration, triage, clinician review lock, queue ordering, department staffing, and admin route protection."),
    "test_cloud_sync.py": ("Cloud DB Persistence Sync", "Snapshot serialization and deserialization across local SQLite, Convex, and Vercel Blob."),
}


def _extract_test_sources(file_path: Path) -> dict[str, dict]:
    source = file_path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source, filename=str(file_path))
    found: dict[str, dict] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            start = node.lineno
            end = getattr(node, "end_lineno", start)
            snippet = "\n".join(lines[start - 1 : end])
            found[node.name] = {
                "line_number": start,
                "end_line": end,
                "code": snippet,
            }
    return found


def _parse_junit(xml_path: Path) -> dict:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    suite_nodes = root.findall("testsuite") if root.tag == "testsuites" else [root]

    grouped: dict[str, dict] = {}
    source_cache: dict[str, dict[str, dict]] = {}
    total = passed = failed = skipped = errors = 0
    total_time = 0.0

    for sn in suite_nodes:
        total_time += float(sn.attrib.get("time", 0.0))
        for tc in sn.findall("testcase"):
            classname = tc.attrib.get("classname", "")
            name = tc.attrib.get("name", "")
            dur_s = float(tc.attrib.get("time", 0.0))

            # Map classname like tests.test_safety_engine -> test_safety_engine.py
            file_stem = classname.split(".")[-1]
            filename = f"{file_stem}.py" if not file_stem.endswith(".py") else file_stem
            file_path = TESTS_DIR / filename

            if filename not in source_cache and file_path.exists():
                source_cache[filename] = _extract_test_sources(file_path)

            status = "PASSED"
            message = ""
            if tc.find("failure") is not None:
                status = "FAILED"
                failed += 1
                message = (tc.find("failure").attrib.get("message") or "")[:300]
            elif tc.find("error") is not None:
                status = "ERROR"
                errors += 1
                message = (tc.find("error").attrib.get("message") or "")[:300]
            elif tc.find("skipped") is not None:
                status = "SKIPPED"
                skipped += 1
            else:
                passed += 1
            total += 1

            meta = source_cache.get(filename, {}).get(name, {})
            if filename not in grouped:
                title, desc = SUITE_LABELS.get(filename, (filename, "Automated verification suite."))
                grouped[filename] = {
                    "file": f"tests/{filename}",
                    "title": title,
                    "description": desc,
                    "total": 0,
                    "passed": 0,
                    "failed": 0,
                    "skipped": 0,
                    "duration_seconds": 0.0,
                    "cases": [],
                }
            bucket = grouped[filename]
            bucket["total"] += 1
            bucket["duration_seconds"] = round(bucket["duration_seconds"] + dur_s, 3)
            if status == "PASSED":
                bucket["passed"] += 1
            elif status == "SKIPPED":
                bucket["skipped"] += 1
            else:
                bucket["failed"] += 1

            bucket["cases"].append(
                {
                    "name": name,
                    "status": status,
                    "duration_ms": round(dur_s * 1000.0, 1),
                    "line_number": meta.get("line_number"),
                    "code": meta.get("code", ""),
                    **({"message": message} if message else {}),
                }
            )

    order = list(SUITE_LABELS.keys())
    suites = sorted(
        grouped.values(),
        key=lambda s: order.index(Path(s["file"]).name) if Path(s["file"]).name in order else 999,
    )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "command": "python3 -m pytest -v tests/",
        "python_version": platform.python_version(),
        "pytest_version": pytest.__version__,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "errors": errors,
            "duration_seconds": round(total_time, 2),
            "pass_rate_pct": round((passed / total) * 100.0, 1) if total else 0.0,
        },
        "suites": suites,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run pytest and write rules/model_test_report.json")
    parser.add_argument("--junit", type=Path, default=None, help="Parse an existing JUnit XML file instead of re-running pytest")
    parser.add_argument("--out", type=Path, default=OUT_PATH, help="Output JSON report path")
    args = parser.parse_args()

    if args.junit:
        report = _parse_junit(args.junit)
    else:
        with tempfile.TemporaryDirectory() as td:
            xml_path = Path(td) / "junit.xml"
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-v", str(TESTS_DIR), f"--junitxml={xml_path}"],
                cwd=str(ROOT_DIR),
                check=False,
            )
            if not xml_path.exists():
                raise RuntimeError("pytest did not produce a JUnit XML report.")
            report = _parse_junit(xml_path)
            if proc.returncode != 0:
                print(f"Warning: pytest exited with code {proc.returncode}; recording exact results.")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    s = report["summary"]
    print(f"Wrote {args.out}: {s['passed']}/{s['total']} passed ({s['pass_rate_pct']}%) in {s['duration_seconds']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
