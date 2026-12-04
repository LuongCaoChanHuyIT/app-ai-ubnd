#!/usr/bin/env python3
"""Run the real unittest suite and record endpoint evidence without product changes.

Run from repo root:
    .venv/bin/python docs/backend-audit/2026-12-04/run_audit.py
Exit status is nonzero whenever a desired-behavior test fails.
"""
import ast
import csv
import inspect
import json
import os
import re
import sys
import time
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent
EVIDENCE = OUT / "evidence"
EVIDENCE.mkdir(exist_ok=True)

from backend.main import app  # noqa: E402

EVENTS = []
CURRENT_TEST = ""


class EndpointRecorder:
    def __init__(self, app):
        self.application = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.application(scope, receive, send)
        status = None
        async def record_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
        try:
            await self.application(scope, receive, record_send)
        finally:
            route = scope.get("route")
            endpoint = scope.get("endpoint")
            EVENTS.append({
                "test": CURRENT_TEST, "method": scope["method"],
                "path": getattr(route, "path", scope["path"]),
                "endpoint": getattr(endpoint, "__name__", ""),
                "status": status or 500,
            })


class AuditResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.observations = []

    def startTest(self, test):
        global CURRENT_TEST
        CURRENT_TEST = test.id()
        super().startTest(test)

    def addSuccess(self, test):
        self.observations.append({"test": test.id(), "result": "pass"})
        super().addSuccess(test)

    def addFailure(self, test, err):
        self.observations.append({"test": test.id(), "result": "fail",
                                  "detail": self._exc_info_to_string(err, test)})
        super().addFailure(test, err)

    def addError(self, test, err):
        self.observations.append({"test": test.id(), "result": "error",
                                  "detail": self._exc_info_to_string(err, test)})
        super().addError(test, err)

    def addSkip(self, test, reason):
        self.observations.append({"test": test.id(), "result": "skip", "detail": reason})
        super().addSkip(test, reason)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.observations.append({"test": subtest.id(), "result": "subtest_fail",
                                      "detail": self._exc_info_to_string(err, subtest)})
        super().addSubTest(test, subtest, err)


def inventory():
    """Index exact endpoint source and declared schemas/guards/SQL dependencies."""
    entries = []
    known_tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS ([a-z_]+)",
                                 (ROOT / "backend/db.py").read_text()))
    for source in sorted((ROOT / "backend/routers").glob("*.py")) + [ROOT / "backend/main.py"]:
        raw = source.read_text()
        tree = ast.parse(raw)
        prefix = ""
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                if getattr(node.value.func, "id", "") == "APIRouter":
                    for kw in node.value.keywords:
                        if kw.arg == "prefix":
                            prefix = ast.literal_eval(kw.value)
        for function in ast.walk(tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in function.decorator_list:
                if not (isinstance(decorator, ast.Call)
                        and isinstance(decorator.func, ast.Attribute)
                        and decorator.func.attr in {"get", "post", "patch", "put", "delete"}
                        and decorator.args):
                    continue
                try:
                    path = prefix + ast.literal_eval(decorator.args[0])
                except (ValueError, TypeError):
                    continue
                text = ast.get_source_segment(raw, function) or ""
                strings = [n.value for n in ast.walk(function)
                           if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                tables = sorted(set(re.findall(
                    r"\b(?:FROM|INTO|UPDATE|JOIN)\s+([a-z_]+)", " ".join(strings), re.I)) & known_tables)
                guards = sorted(set(re.findall(
                    r"\b(?:get_actor|_?require_[a-z_]+|_?assert_[a-z_]+|enforce_[a-z_]+|_load_[a-z_]+)\b", text)))
                entries.append({
                    "method": decorator.func.attr.upper(), "path": path,
                    "router": str(source.relative_to(ROOT)),
                    "function": function.name, "line": function.lineno,
                    "guards": guards, "tables": tables,
                    "input_schema": [ast.unparse(a.annotation) for a in function.args.args
                                     if a.annotation and a.arg not in {"actor", "request", "response"}],
                    "commits": sum(isinstance(n, ast.Call)
                                   and isinstance(n.func, ast.Attribute) and n.func.attr == "commit"
                                   for n in ast.walk(function)),
                    "audit_call": "log_audit(" in text,
                })
    return entries


def main():
    index = inventory()
    expected = {(row["method"], row["path"]) for row in index}
    openapi = {(method.upper(), path) for path, methods in app.openapi()["paths"].items()
               for method in methods if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}}
    assert len(index) == len(expected), "Duplicate endpoint registration"
    assert expected == openapi, {"source_only": list(expected - openapi), "runtime_only": list(openapi - expected)}
    app.add_middleware(EndpointRecorder)
    start = time.monotonic()
    with (EVIDENCE / "full-suite.log").open("w") as stream:
        suite = unittest.defaultTestLoader.discover(str(ROOT / "backend/tests"), pattern="test_*.py",
                                                   top_level_dir=str(ROOT))
        result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=AuditResult).run(suite)
    summary = dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                   skipped=len(result.skipped), seconds=round(time.monotonic()-start, 3),
                   endpoint_count=len(index))
    (EVIDENCE / "test-results.json").write_text(json.dumps(
        {"summary": summary, "tests": result.observations}, ensure_ascii=False, indent=2))
    (EVIDENCE / "endpoint-events.json").write_text(json.dumps(EVENTS, ensure_ascii=False, indent=2))
    (OUT / "source-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2))
    by_name = defaultdict(list)
    for event in EVENTS:
        by_name[(event["method"], event["endpoint"])].append(event)
    findings_path = OUT / "findings.json"
    findings = json.loads(findings_path.read_text()) if findings_path.exists() else []
    rule_groups = {"ai_conversations.py": "BR-AI", "auth_router.py": "BR-AUTH",
                   "dispatches_and_tasks.py": "BR-DOC/BR-TASK", "docs_and_files.py": "BR-KB/BR-FILE",
                   "drafting_v2.py": "BR-DRAFT", "executive_ops.py": "BR-METRIC/BR-FEEDBACK",
                   "notebooks_and_kb.py": "BR-KB/BR-AI", "ops_and_admin.py": "BR-TASK/BR-ORG",
                   "org_and_profile.py": "BR-ORG/BR-NOTIFY", "workspace.py": "BR-AUTH/BR-AI"}
    fields = ["method", "path", "router", "business_rule", "roles", "tenant_scope",
              "test_reference", "static_review", "runtime_result", "finding_ids"]
    with (OUT / "endpoint-coverage.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in index:
            events = by_name[(row["method"], row["function"])]
            behavior = [e for e in events if "test_all_routes_reject_anonymous" not in e["test"]]
            statuses = sorted({e["status"] for e in behavior})
            ids = [f["id"] for f in findings if [row["method"], row["path"]] in f["endpoints"]]
            writer.writerow(dict(
                method=row["method"], path=row["path"],
                router=row["router"] + ":" + str(row["line"]),
                business_rule=rule_groups.get(Path(row["router"]).name, "BR-OPS") + "; " + row["function"],
                roles=";".join(row["guards"]) or "public/config-dependent",
                tenant_scope="actor.db_path" if "get_actor" in row["guards"]
                             or any(g.startswith("require_") for g in row["guards"])
                             else "request/config",
                test_reference=";".join(sorted({e["test"] for e in behavior})),
                static_review="structural-index;" + ("targeted-findings:" + ",".join(ids)
                                                     if ids else "no-manual-finding-recorded"),
                runtime_result=("behavior-observed:" + ",".join(map(str, statuses))) if behavior
                               else "auth-probe-only" if events else "not-observed",
                finding_ids=";".join(ids),
            ))
    summary["behavior_observed_endpoints"] = sum(
        any("test_all_routes_reject_anonymous" not in e["test"]
            for e in by_name[(r["method"], r["function"])]) for r in index)
    (EVIDENCE / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
