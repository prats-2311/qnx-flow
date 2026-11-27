from typing import Any, Dict, List


def agent_failures(
    report: Dict[str, Any],
    expected_cases: int,
    expected_prio: int = 60,
    require_os: bool = False,
) -> List[str]:
    """Validate runtime agent proof metadata from parsed serial report."""
    agent = report.get("agent") or {}
    if not agent:
        return [
            "missing [QNX-FLOW-AGENT] metadata "
            "(measure_policy, measure_prio, reporter_prio, runmask, resmgr, resmgr_read_ok, msgsend_batches)"
        ]

    failures: List[str] = []

    policy = agent.get("measure_policy")
    if policy != "FIFO":
        failures.append(f"measure_policy={policy!r} (expected 'FIFO')")

    m_prio_raw = agent.get("measure_prio")
    m_prio = None
    try:
        m_prio = int(m_prio_raw)
    except (TypeError, ValueError):
        failures.append(f"measure_prio={m_prio_raw!r} (missing or non-integer)")
    else:
        if m_prio != expected_prio:
            failures.append(f"measure_prio={m_prio} (expected {expected_prio})")

    r_prio_raw = agent.get("reporter_prio")
    try:
        r_prio = int(r_prio_raw)
    except (TypeError, ValueError):
        failures.append(f"reporter_prio={r_prio_raw!r} (missing or non-integer)")
    else:
        ceil = m_prio if m_prio is not None else expected_prio
        if r_prio <= 0 or r_prio >= ceil:
            failures.append(f"reporter_prio={r_prio} (must be > 0 and < {ceil})")

    runmask_raw = agent.get("runmask")
    try:
        mask_val = int(str(runmask_raw), 16)
    except (TypeError, ValueError):
        failures.append(f"runmask={runmask_raw!r} (missing or invalid hex)")
    else:
        if mask_val != 0x1:
            failures.append(f"runmask={runmask_raw!r} (expected '0x1')")

    resmgr = agent.get("resmgr")
    if resmgr != "/dev/qnxflow":
        failures.append(f"resmgr={resmgr!r} (expected '/dev/qnxflow')")

    resmgr_read_ok = agent.get("resmgr_read_ok")
    if resmgr_read_ok != "1":
        failures.append(f"resmgr_read_ok={resmgr_read_ok!r} (expected '1')")

    batches_raw = agent.get("msgsend_batches")
    try:
        batches = int(batches_raw)
    except (TypeError, ValueError):
        failures.append(f"msgsend_batches={batches_raw!r} (missing or non-integer)")
    else:
        if batches != expected_cases:
            failures.append(f"msgsend_batches={batches} (expected {expected_cases})")

    if require_os:
        sysname = agent.get("sysname")
        if sysname != "QNX":
            failures.append(f"sysname={sysname!r} (expected 'QNX')")

    return failures
