"""Production Compose must not deadlock API /readyz against worker startup."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROD = (ROOT / "deploy/docker/docker-compose.prod.yml").read_text(encoding="utf-8")


def _service_block(name: str) -> str:
    marker = f"  {name}:\n"
    start = PROD.index(marker)
    rest = PROD[start + len(marker) :]
    # Next top-level service or networks/volumes
    lines = []
    for line in rest.splitlines():
        if line.startswith("  ") and not line.startswith("    ") and line.strip().endswith(":"):
            break
        if line.startswith("networks:") or line.startswith("volumes:"):
            break
        lines.append(line)
    return "\n".join(lines)


def test_api_healthcheck_keeps_readyz():
    api = _service_block("api")
    assert "/readyz" in api
    assert "AIHUB_READYZ_SOFT_WORKER" not in PROD
    assert "AIHUB_READYZ_SOFT_REDIS" not in PROD


def test_worker_does_not_wait_for_api_healthy():
    worker = _service_block("worker")
    assert "condition: service_started" in worker
    assert "api:" in worker
    # The previous cycle waited for API healthy while /readyz needed the worker.
    depends = worker.split("depends_on:", 1)[1].split("healthcheck:", 1)[0]
    assert "service_healthy" in depends  # redis still required
    api_dep = depends.split("api:", 1)[1]
    assert "service_started" in api_dep
    assert "service_healthy" not in api_dep.split("healthcheck", 1)[0]


def test_prod_api_voice_extra_is_explicit():
    api = _service_block("api")
    assert "AIHUB_WITH_VOICE" in api
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    av_block = lock.split('[[package]]\nname = "av"\n', 1)[1].split("[[package]]", 1)[0]
    assert 'version = "14.2.0"' in av_block
    assert "wheels =" in av_block
    assert "manylinux" in av_block
    assert "cp312-cp312-manylinux" in av_block


def test_readyz_smoke_retries_until_json_ok():
    src = (ROOT / "deploy/scripts/readyz_startup_smoke.sh").read_text(encoding="utf-8")
    assert 'if [[ -n "$body" ]]' in src
    assert "worker_heartbeat" in src
    # curl -f returns empty while /readyz is 503; empty must not be parsed as JSON.
    assert 'curl -fsS "http://127.0.0.1:${API_PORT}/readyz"' in src


def test_seed_requires_matching_hub_id():
    src = (ROOT / "apps/api/src/ai_hub_api/factory.py").read_text(encoding="utf-8")
    assert "hub.hub_id != settings.hub_id" in src
    assert "hub_id=settings.hub_id" in src
    smoke = (ROOT / "deploy/scripts/readyz_startup_smoke.sh").read_text(encoding="utf-8")
    assert 'hub_id: {hub_id}' in smoke
    install = (ROOT / "deploy/scripts/install.sh").read_text(encoding="utf-8")
    assert "must equal instance" in install


def test_install_prod_waits_readyz():
    src = (ROOT / "deploy/scripts/install.sh").read_text(encoding="utf-8")
    assert "/readyz" in src
    assert "--dry-run" in src
    prod_branch = src.split('if [[ "$PROFILE" != "dev" ]]; then', 1)[1]
    assert "/readyz" in prod_branch.split("else", 1)[0]
