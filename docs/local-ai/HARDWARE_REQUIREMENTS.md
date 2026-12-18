# Hardware Requirements

These are **guidance profiles for testing and scheduling**, not guaranteed model SLAs.

| Profile | RAM | VRAM | Expected scheduler behaviour (sim) |
|---------|-----|------|-------------------------------------|
| Small VPS | 4 GiB | 0 | Local inference often disabled / reserve-only |
| Basic laptop | 8 GiB | 0 | Compact or cloud |
| Mid system | 16 GiB | 0 | Compact by memory estimate |
| Work laptop | 32 GiB | 0 | CPU models by budget |
| GPU system | 32 GiB | 12 GiB | RAM+VRAM gated selection |
| Workstation | 64 GiB | 24 GiB | Broader local set |

Mandatory regression scenario: **~28 GiB available → large model → Docker shrink → ~21 GiB → compact or fail large** (see `tests/test_local_ai_hardware_profiles.py`).

Always re-sample Resource Snapshot before tasks; Docker/cgroup changes invalidate prior fit.
