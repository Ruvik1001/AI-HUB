#!/usr/bin/env python3
"""Print chaos catalog status — defaults every scenario to NOT RUN until marked.

Does not inject failures. Honest operator aid only.
"""

from __future__ import annotations

from pathlib import Path

CATALOG = Path(__file__).with_name("CHAOS_CATALOG.md")

# Override only after a real run with evidence attached.
RESULTS: dict[str, str] = {
    "C-01": "NOT RUN",
    "C-02": "NOT RUN",
    "C-03": "NOT RUN",
    "C-04": "NOT RUN",
    "C-05": "NOT RUN",
    "C-06": "NOT RUN",
    "C-07": "NOT RUN",
    "C-08": "NOT RUN",
    "C-09": "NOT RUN",
    "C-10": "NOT RUN",
}


def main() -> None:
    print("Chaos catalog status (Prompt 13)")
    print(f"catalog: {CATALOG}")
    for cid, status in RESULTS.items():
        assert status in {"PASS", "FAIL", "NOT RUN"}, status
        print(f"  {cid}: {status}")
    passed = sum(1 for s in RESULTS.values() if s == "PASS")
    failed = sum(1 for s in RESULTS.values() if s == "FAIL")
    not_run = sum(1 for s in RESULTS.values() if s == "NOT RUN")
    print(f"summary: PASS={passed} FAIL={failed} NOT_RUN={not_run}")
    if not_run:
        print("NOTE: unrun chaos tests are NOT RUN (not PASS).")


if __name__ == "__main__":
    main()
