"""
Test automation runner for SEI to Advent dbt project.
Runs dbt tests + custom DuckDB validations and generates an HTML report.

Usage:
    python scripts/run_tests.py
"""

import subprocess
import json
import os
import sys
from datetime import datetime
from pathlib import Path

DB_PATH = os.environ.get("DUCKDB_PATH", "dbt_sei_to_advent.duckdb")
PROJECT_DIR = os.path.join(os.path.dirname(__file__), "..")
REPORTS_DIR = os.path.join(PROJECT_DIR, "reports")
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

os.makedirs(REPORTS_DIR, exist_ok=True)


def run_dbt_tests():
    """Run dbt tests and parse results."""
    print("\n" + "=" * 60)
    print("  PHASE 1: dbt Tests")
    print("=" * 60)

    results = []
    summary = {"passed": 0, "failed": 0, "warned": 0, "errored": 0}

    try:
        proc = subprocess.run(
            ["dbt", "test", "--project-dir", PROJECT_DIR],
            capture_output=True, text=True, cwd=PROJECT_DIR
        )

        run_results_path = os.path.join(PROJECT_DIR, "target", "run_results.json")
        if os.path.exists(run_results_path):
            with open(run_results_path) as f:
                data = json.load(f)
            for r in data.get("results", []):
                name = r.get("unique_id", "").replace("test.", "")
                status = r.get("status", "error")
                results.append({
                    "name": name,
                    "status": status,
                    "message": r.get("message", ""),
                    "time": round(r.get("execution_time", 0), 3),
                    "category": categorize(name)
                })
                if status == "pass": summary["passed"] += 1
                elif status == "fail": summary["failed"] += 1
                elif status == "warn": summary["warned"] += 1
                else: summary["errored"] += 1

        print(f"  Results: {summary['passed']} passed, {summary['failed']} failed, {summary['warned']} warned")

    except Exception as e:
        print(f"  ERROR: {e}")
        results.append({"name": "dbt_execution", "status": "error", "message": str(e), "time": 0, "category": "Execution"})
        summary["errored"] += 1

    return results, summary


def run_duckdb_validations():
    """Run custom DuckDB validations."""
    print("\n" + "=" * 60)
    print("  PHASE 2: DuckDB Data Validations")
    print("=" * 60)

    results = []
    summary = {"passed": 0, "failed": 0}

    try:
        import duckdb
        con = duckdb.connect(DB_PATH, read_only=True)

        checks = [
            # Schema checks
            ("Schema: SECURITY_ID exists in mart", "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='main_marts' AND table_name='advent_securities' AND column_name='SECURITY_ID'", lambda v: v >= 1),
            ("Schema: STRATEGY_CODE exists in mart", "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='main_marts' AND table_name='advent_securities' AND column_name='STRATEGY_CODE'", lambda v: v >= 1),
            ("Schema: STRATEGY_DESCRIPTION exists in mart", "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='main_marts' AND table_name='advent_securities' AND column_name='STRATEGY_DESCRIPTION'", lambda v: v >= 1),
            ("Schema: _L1_MAPPING_METHOD exists in mart", "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='main_marts' AND table_name='advent_securities' AND column_name='_L1_MAPPING_METHOD'", lambda v: v >= 1),
            ("Schema: _L2_MAPPING_METHOD exists in mart", "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='main_marts' AND table_name='advent_securities' AND column_name='_L2_MAPPING_METHOD'", lambda v: v >= 1),

            # Row count reconciliation
            ("Reconciliation: mart rows = source rows",
             "SELECT ABS((SELECT COUNT(*) FROM main_marts.advent_securities) - (SELECT COUNT(*) FROM raw_sei.securities))",
             lambda v: v == 0),
            ("Reconciliation: mart rows = staging rows",
             "SELECT ABS((SELECT COUNT(*) FROM main_marts.advent_securities) - (SELECT COUNT(*) FROM main_staging.stg_sei_securities))",
             lambda v: v == 0),

            # Completeness
            ("Completeness: no NULL SECURITY_ID in mart",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE SECURITY_ID IS NULL", lambda v: v == 0),
            ("Completeness: no NULL ASSET_CLASS_CODE in mart",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE ASSET_CLASS_CODE IS NULL", lambda v: v == 0),
            ("Completeness: no NULL STRATEGY_CODE in mart",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE STRATEGY_CODE IS NULL", lambda v: v == 0),
            ("Completeness: no NULL STRATEGY_DESCRIPTION in mart",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE STRATEGY_DESCRIPTION IS NULL", lambda v: v == 0),

            # Uniqueness
            ("Uniqueness: SECURITY_ID unique in mart",
             "SELECT COUNT(*) - COUNT(DISTINCT SECURITY_ID) FROM main_marts.advent_securities", lambda v: v == 0),

            # Format checks
            ("Format: BASE_CURRENCY is 3 chars",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE LENGTH(BASE_CURRENCY) != 3 AND BASE_CURRENCY IS NOT NULL",
             lambda v: v == 0),
            ("Format: COUNTRY_CODE is 2 chars",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE LENGTH(COUNTRY_CODE) != 2 AND COUNTRY_CODE IS NOT NULL",
             lambda v: v == 0),

            # SEI leakage detection
            ("Leakage: no SEI codes in ASSET_CLASS column",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE ASSET_CLASS LIKE '%EQ_DOM%' OR ASSET_CLASS LIKE '%FI_GOV%' OR ASSET_CLASS LIKE '%ALT_HF%'",
             lambda v: v == 0),

            # Mapping method distribution
            ("Quality: FALLBACK L1 mappings < 20%",
             """SELECT CASE WHEN
                (SELECT COUNT(*) FROM main_marts.advent_securities WHERE _L1_MAPPING_METHOD = 'FALLBACK') * 1.0 /
                NULLIF((SELECT COUNT(*) FROM main_marts.advent_securities), 0) > 0.2
                THEN 1 ELSE 0 END""",
             lambda v: v == 0),

            # Orphan checks
            ("Integrity: no orphaned securities (source missing from mart)",
             """SELECT COUNT(*) FROM raw_sei.securities s
                LEFT JOIN main_marts.advent_securities m ON CAST(s.sec_id AS VARCHAR) = m.SECURITY_ID
                WHERE m.SECURITY_ID IS NULL""",
             lambda v: v == 0),

            # Strategy mapping coverage
            ("Coverage: all securities have L2 strategy mapping",
             "SELECT COUNT(*) FROM main_marts.advent_securities WHERE STRATEGY_CODE IS NULL OR STRATEGY_DESCRIPTION IS NULL",
             lambda v: v == 0),
        ]

        for name, query, check_fn in checks:
            try:
                value = con.execute(query).fetchone()[0]
                passed = check_fn(value)
                results.append({"name": name, "status": "passed" if passed else "failed", "observed": str(value), "category": name.split(":")[0].strip()})
                if passed: summary["passed"] += 1
                else: summary["failed"] += 1
            except Exception as e:
                results.append({"name": name, "status": "error", "observed": str(e), "category": "Error"})
                summary["failed"] += 1

        con.close()
        print(f"  Results: {summary['passed']} passed, {summary['failed']} failed")

    except ImportError:
        print("  WARNING: duckdb not installed. Skipping.")
    except Exception as e:
        print(f"  ERROR: {e}")

    return results, summary


def categorize(name):
    n = name.lower()
    if "unique" in n: return "Uniqueness"
    elif "not_null" in n: return "Completeness"
    elif "accepted_values" in n: return "Validity"
    elif "rowcount" in n or "reconcil" in n: return "Reconciliation"
    elif "relationship" in n: return "Referential Integrity"
    else: return "Other"


def generate_report(dbt_results, dbt_summary, db_results, db_summary):
    """Generate HTML report."""
    total_p = dbt_summary["passed"] + db_summary["passed"]
    total_f = dbt_summary["failed"] + db_summary["failed"] + dbt_summary.get("errored", 0)
    total = total_p + total_f
    status = "PASSED" if total_f == 0 else "FAILED"
    color = "#27ae60" if status == "PASSED" else "#e74c3c"
    pct = round(total_p / max(total, 1) * 100, 1)

    def rows_html(items, cols):
        html = ""
        for item in items:
            s = item["status"]
            bc = "passed" if s in ("pass", "passed") else ("warned" if s == "warn" else "failed")
            vals = [item.get(c, "") for c in cols]
            html += f"<tr>{''.join(f'<td>{v}</td>' for v in vals[:-1])}<td><span class=\"badge {bc}\">{s}</span></td></tr>\n"
        return html

    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Test Report</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f5f7fa;color:#2d3748;line-height:1.6}}
.c{{max-width:1100px;margin:0 auto;padding:20px}}.hdr{{background:linear-gradient(135deg,#1a365d,#2c5282);color:#fff;padding:28px;border-radius:12px;margin-bottom:20px}}
.hdr h1{{font-size:22px}}.hdr .sub{{opacity:.7;font-size:13px;margin-top:4px}}
.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}}.card{{background:#fff;border-radius:10px;padding:18px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.1)}}
.card .n{{font-size:32px;font-weight:700}}.card .l{{font-size:12px;color:#718096;margin-top:2px}}.card.p .n{{color:#27ae60}}.card.f .n{{color:#e74c3c}}.card.t .n{{color:#3182ce}}
.ob{{display:inline-block;padding:5px 18px;border-radius:6px;font-size:15px;font-weight:700;color:#fff;background:{color}}}
.sec{{background:#fff;border-radius:10px;padding:22px;margin-bottom:16px;box-shadow:0 1px 3px rgba(0,0,0,.1)}}.sec h2{{font-size:16px;margin-bottom:14px;color:#1a365d;border-bottom:2px solid #e2e8f0;padding-bottom:6px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th{{background:#edf2f7;color:#4a5568;padding:8px 10px;text-align:left;font-weight:600}}td{{padding:7px 10px;border-bottom:1px solid #e2e8f0}}tr:hover{{background:#f7fafc}}
.badge{{display:inline-block;padding:2px 10px;border-radius:12px;font-size:11px;font-weight:600;text-transform:uppercase}}.badge.passed{{background:#c6f6d5;color:#22543d}}.badge.failed{{background:#fed7d7;color:#822727}}.badge.warned{{background:#fefcbf;color:#744210}}
.pb{{height:8px;background:#e2e8f0;border-radius:4px;overflow:hidden;margin-top:8px}}.pf{{height:100%;border-radius:4px;background:#48bb78}}
.ft{{text-align:center;padding:16px;color:#a0aec0;font-size:11px}}
</style></head><body><div class="c">
<div class="hdr"><h1>SEI to Advent Advantage - Test Report</h1><div class="sub">Generated: {datetime.now().strftime("%B %d, %Y %I:%M %p")}</div></div>
<div class="cards">
<div class="card"><div class="ob">{status}</div><div class="l">Overall</div></div>
<div class="card t"><div class="n">{total}</div><div class="l">Total Tests</div></div>
<div class="card p"><div class="n">{total_p}</div><div class="l">Passed</div></div>
<div class="card f"><div class="n">{total_f}</div><div class="l">Failed</div></div>
</div>
<div class="sec"><h2>Pass Rate</h2><div style="display:flex;justify-content:space-between;font-size:12px;color:#718096"><span>{total_p}/{total}</span><span>{pct}%</span></div><div class="pb"><div class="pf" style="width:{pct}%"></div></div></div>
<div class="sec"><h2>Phase 1: dbt Tests ({dbt_summary['passed']}/{dbt_summary['passed']+dbt_summary['failed']+dbt_summary.get('errored',0)})</h2>
<table><thead><tr><th>Test</th><th>Category</th><th>Time(s)</th><th>Status</th></tr></thead><tbody>
"""
    for t in dbt_results:
        s = t["status"]
        bc = "passed" if s == "pass" else ("warned" if s == "warn" else "failed")
        html += f"<tr><td>{t['name']}</td><td>{t['category']}</td><td>{t.get('time','')}</td><td><span class=\"badge {bc}\">{s}</span></td></tr>\n"

    html += f"""</tbody></table></div>
<div class="sec"><h2>Phase 2: Data Validations ({db_summary['passed']}/{db_summary['passed']+db_summary['failed']})</h2>
<table><thead><tr><th>Check</th><th>Category</th><th>Observed</th><th>Status</th></tr></thead><tbody>
"""
    for t in db_results:
        bc = "passed" if t["status"] == "passed" else "failed"
        html += f"<tr><td>{t['name']}</td><td>{t.get('category','')}</td><td>{t.get('observed','')}</td><td><span class=\"badge {bc}\">{t['status']}</span></td></tr>\n"

    html += f"""</tbody></table></div>
<div class="ft">SEI to Advent Test Automation &bull; {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</div>
</div></body></html>"""

    report_path = os.path.join(REPORTS_DIR, f"test_report_{TIMESTAMP}.html")
    latest_path = os.path.join(REPORTS_DIR, "test_report_latest.html")
    with open(report_path, "w") as f: f.write(html)
    with open(latest_path, "w") as f: f.write(html)
    print(f"\n  Report: {report_path}")
    return report_path


def main():
    print("\n" + "=" * 60)
    print("  SEI to Advent - Test Automation")
    print("=" * 60)

    dbt_results, dbt_summary = run_dbt_tests()
    db_results, db_summary = run_duckdb_validations()
    generate_report(dbt_results, dbt_summary, db_results, db_summary)

    total_f = dbt_summary["failed"] + dbt_summary.get("errored", 0) + db_summary["failed"]
    print("\n" + "=" * 60)
    print(f"  {'PASSED' if total_f == 0 else 'FAILED'}")
    print("=" * 60)
    sys.exit(0 if total_f == 0 else 1)


if __name__ == "__main__":
    main()
