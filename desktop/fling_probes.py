# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Reachability checks shared by the Windows and Linux desktop clients. No Qt or sockets."""
from concurrent.futures import ThreadPoolExecutor


def snapshot(devices, selected):
    """Keep the original address paired with its result if discovery changes it mid-check."""
    batch = [dict(device) for device in devices]
    if selected and all(d["ip"] != selected["ip"] for d in batch):
        batch.append(dict(selected))
    return batch


def prefer_port(port, defaults):
    """Try the advertised port once, including when it is also a default."""
    return (port, *(value for value in defaults if value != port))


def run_batch(devices, probe):
    """Already on a background worker. Only fan out when there is more than one device."""
    if len(devices) <= 1:
        return {device["ip"]: probe(device) for device in devices}
    with ThreadPoolExecutor(max_workers=min(8, len(devices))) as pool:
        return dict(zip((device["ip"] for device in devices), pool.map(probe, devices)))


def link_unsure(known, fails) -> bool:
    """One failed check, nothing shown yet: the next check decides, so it comes sooner."""
    return fails == 1 and known is not False


def link_step(known, fails, on):
    """One check of a TV → (known, fails, say). `on`: what the check found, True / False / None.
    `known` is what the dot, the tray icon and the toasts go by. say: True "answers again", False
    "stopped answering", None nothing. Not answering counts after two failed checks in a row; the
    first state after the start is only remembered."""
    if on is None:
        return known, fails, None
    if on:
        return True, 0, (True if known is False else None)
    fails += 1
    if fails < 2 or known is False:
        return known, fails, None
    return False, fails, (False if known is True else None)


def apply_results(links, results, settling):
    """Update consecutive misses in place. Keep only confirmed capabilities."""
    online, notices, caps = {}, {}, {}
    for ip, (answer, ports) in results.items():
        if settling and answer is False:
            continue
        known, fails, notices[ip] = link_step(*links.get(ip, (None, 0)), answer)
        links[ip] = (known, fails)
        online[ip] = None if answer is None else known
        if ports:
            caps[ip] = ports
    return online, notices, caps


def summary(samples):
    durations = sorted(ms for ms, status in samples if status == "ok")
    return {
        "checks": len(samples),
        "errors": sum(status == "error" for _, status in samples),
        "stale": sum(status == "stale" for _, status in samples),
        "p95_ms": durations[(95 * len(durations) - 1) // 100] if durations else None,
    }
