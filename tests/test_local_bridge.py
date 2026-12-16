from pathlib import Path

import pytest
from ai_hub_local_bridge.fs import LocalWorkspaceFS


def test_bridge_blocks_env(tmp_path: Path):
    (tmp_path / ".env").write_text("TOKEN=secret-value")
    (tmp_path / "app.py").write_text("print('hi')")
    fs = LocalWorkspaceFS([str(tmp_path)])
    assert "hi" in fs.read(str(tmp_path / "app.py"))
    with pytest.raises(PermissionError):
        fs.read(str(tmp_path / ".env"))
