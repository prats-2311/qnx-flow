import re
from typing import Any, Dict, Iterable, List, Union

_TEST_RE = re.compile(
    r'\[QNX-FLOW-TEST\]\s+name="([^"]+)"\s+status=([A-Z]+)\s+cycles=(\d+)\s+us=([0-9.]+)(?:\s+reason="([^"]*)")?'
)
_SUMMARY_RE = re.compile(
    r'\[QNX-FLOW-SUMMARY\]\s+total=(\d+)\s+passed=(\d+)\s+failed=(\d+)'
)
_AB_RE = re.compile(
    r'\[QNX-FLOW-AB\]\s+name="([^"]+)"\s+verdict=(REGRESSION|PAR|FASTER|INSUFFICIENT)\b'
)
_AB_SAMPLES_RE = re.compile(
    r'\[QNX-FLOW-AB-SAMPLES\]\s+name="([^"]+)"\s+arm=([AB])\s+cycles=(\S+)'
)
_CRASH_RE = re.compile(
    r'(Process \d+ \([^)]*\) terminated (?:SIG[A-Z0-9]+|code[= ]\d+)[^\r\n]*|'
    r'Memory fault(?:\s*\(core dumped\))?|'
    r'core dumped|'
    r'Shutdown\[\d+,\d+\][^\r\n]*|'
    r'Kernel panic[^\r\n]*)'
)


def parse_serial(lines: Union[str, Iterable[str]]) -> Dict[str, Any]:
    """Parse QNX serial output lines into a structured test report.

    Only test, summary, AB sample, and agent lines between
    [QNX-FLOW-REPORT-START] and [QNX-FLOW-REPORT-END] are recorded.
    Kernel crash indicators are scanned across the entire log.
    """
    raw_lines: Iterable[str] = lines.splitlines() if isinstance(lines, str) else lines

    tests: List[Dict[str, Any]] = []
    summary = {"total": 0, "passed": 0, "failed": 0}
    ab_verdicts: Dict[str, str] = {}
    ab_samples: Dict[str, Dict[str, List[int]]] = {}
    agent: Dict[str, str] = {}
    crashed = False
    crash_reason = ""
    in_report = False
    complete = False

    for raw in raw_lines:
        for subline in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            clean = subline.strip()
            if not clean:
                continue

            if not crashed:
                m_crash = _CRASH_RE.search(clean)
                if m_crash:
                    crashed = True
                    crash_reason = m_crash.group(1).strip()

            if "[QNX-FLOW-REPORT-START]" in clean:
                in_report = True
                complete = False
                continue

            if in_report and "[QNX-FLOW-REPORT-END]" in clean:
                in_report = False
                complete = True
                continue

            if not in_report:
                continue

            m_test = _TEST_RE.search(clean)
            if m_test:
                tests.append({
                    "name": m_test.group(1),
                    "status": m_test.group(2),
                    "cycles": int(m_test.group(3)),
                    "us": float(m_test.group(4)),
                    "reason": m_test.group(5) if m_test.group(5) else "",
                })
                continue

            m_sum = _SUMMARY_RE.search(clean)
            if m_sum:
                summary = {
                    "total": int(m_sum.group(1)),
                    "passed": int(m_sum.group(2)),
                    "failed": int(m_sum.group(3)),
                }
                continue

            m_samples = _AB_SAMPLES_RE.search(clean)
            if m_samples:
                parts = m_samples.group(3).split(",")
                if parts and all(p.isdigit() for p in parts):
                    values = [int(p) for p in parts]
                    entry = ab_samples.setdefault(m_samples.group(1), {"A": [], "B": []})
                    entry[m_samples.group(2)].extend(values)
                continue

            if "[QNX-FLOW-AGENT]" in clean:
                idx = clean.index("[QNX-FLOW-AGENT]") + len("[QNX-FLOW-AGENT]")
                for token in clean[idx:].strip().split():
                    if "=" in token:
                        k, v = token.split("=", 1)
                        if k:
                            agent[k] = v
                continue

            m_ab = _AB_RE.search(clean)
            if m_ab:
                ab_verdicts[m_ab.group(1)] = m_ab.group(2)
                continue

    return {
        "tests": tests,
        "summary": summary,
        "ab_verdicts": ab_verdicts,
        "ab_samples": ab_samples,
        "agent": agent,
        "crashed": crashed,
        "crash_reason": crash_reason,
        "complete": complete,
    }


def overall_passed(report: Dict[str, Any], exit_code: int) -> bool:
    """Return True only if QEMU exited 0, the report ended cleanly, no crash
    occurred, at least one test ran, every test passed, and summary agrees."""
    if exit_code != 0:
        return False
    if not report.get("complete", False):
        return False
    if report.get("crashed", False):
        return False

    tests = report.get("tests")
    if not tests:
        return False
    if any(t.get("status") != "PASS" for t in tests):
        return False

    summary = report.get("summary") or {}
    if summary.get("failed") != 0:
        return False
    if summary.get("total") != len(tests) or summary.get("passed") != len(tests):
        return False

    return True
