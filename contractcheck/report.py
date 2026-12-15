"""Render a validation Report as text, Markdown, JSON or JUnit XML."""
from __future__ import annotations

import json
from xml.sax.saxutils import escape, quoteattr

from .validate import Report


def _ex(f) -> str:
    if not f.examples:
        return ""
    parts = [f"row {e['row']}: " + (repr(e['value']) if e['value'] is not None else "(empty)") for e in f.examples]
    return " (e.g. " + "; ".join(parts) + ")"


def to_text(r: Report) -> str:
    status = "PASSED" if r.passed else "FAILED"
    lines = [f"{r.dataset} (contract v{r.contract_version}): {status}",
             f"{r.rows} rows, {r.checks_run} checks, {len(r.errors)} errors, {len(r.warnings)} warnings"]
    for f in r.findings:
        where = f"[{f.column}] " if f.column else ""
        lines.append(f"  {f.severity.upper():5} {f.check}: {where}{f.message}{_ex(f)}")
    return "\n".join(lines) + "\n"


def to_markdown(r: Report) -> str:
    status = "passed" if r.passed else "failed"
    out = [f"# Data contract check: {r.dataset}", "",
           f"Contract v{r.contract_version}, {r.rows} rows, {r.checks_run} checks: **{status}** "
           f"({len(r.errors)} errors, {len(r.warnings)} warnings).", ""]
    if r.findings:
        out += ["| Severity | Check | Column | Rows | Problem | Examples |", "|---|---|---|---|---|---|"]
        for f in r.findings:
            ex = "; ".join(f"row {e['row']}: " + (f"`{e['value']}`" if e['value'] is not None else "(empty)")
                           for e in f.examples) or "-"
            out.append(f"| {f.severity} | {f.check} | {f.column or '-'} | {f.failing_rows or '-'} | "
                       f"{f.message.replace('|', '/')} | {ex.replace('|', '/')} |")
    else:
        out.append("No findings.")
    return "\n".join(out) + "\n"


def to_json(r: Report) -> str:
    return json.dumps(r.to_dict(), indent=2) + "\n"


def to_junit(r: Report) -> str:
    """One test case per finding, plus one passing case when there are none.

    Warnings are reported as passing cases with system-out, so they show up
    in CI without failing the build.
    """
    failures = len(r.errors)
    cases = []
    for f in r.findings:
        name = quoteattr(f"{f.check}:{f.column or 'dataset'}")
        body = escape(f.message + _ex(f))
        if f.severity == "error":
            cases.append(f'    <testcase classname={quoteattr(r.dataset)} name={name}>'
                         f'<failure message={quoteattr(f.message)}>{body}</failure></testcase>')
        else:
            cases.append(f'    <testcase classname={quoteattr(r.dataset)} name={name}>'
                         f'<system-out>WARN {body}</system-out></testcase>')
    if not cases:
        cases.append(f'    <testcase classname={quoteattr(r.dataset)} name="contract"/>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<testsuite name={quoteattr("contractcheck:" + r.dataset)} tests="{len(cases)}" '
            f'failures="{failures}">\n' + "\n".join(cases) + "\n</testsuite>\n")


FORMATS = {"text": to_text, "md": to_markdown, "json": to_json}
