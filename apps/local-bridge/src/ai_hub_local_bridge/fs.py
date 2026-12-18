from __future__ import annotations

import os
from pathlib import Path

from ai_hub_privacy.redaction import is_path_allowed, redact_secrets


def _is_unc(p: str | Path) -> bool:
    s = str(p)
    return s.startswith("\\\\") or s.startswith("//") or s.lower().startswith("\\\\?\\unc\\")


class LocalWorkspaceFS:
    def __init__(self, allow_roots: list[str]):
        roots: list[str] = []
        for r in allow_roots:
            if _is_unc(r):
                raise PermissionError("UNC roots are not allowed")
            roots.append(str(Path(r).resolve()))
        self.allow_roots = roots

    def _resolve(self, path: str) -> Path:
        if not path or "\0" in path:
            raise PermissionError("Invalid path")
        if _is_unc(path):
            raise PermissionError("UNC paths are not allowed")
        if path.startswith("\\\\?\\") or path.startswith("//"):
            raise PermissionError("Extended/device paths are not allowed")
        p = Path(path)
        if not p.is_absolute():
            # relative to first root
            p = Path(self.allow_roots[0]) / path
        try:
            resolved = p.resolve(strict=False)
        except OSError as exc:
            raise PermissionError(f"Path not allowed: {path}") from exc
        # Symlink escape: compare realpath of existing parents
        check = resolved
        if resolved.exists():
            check = Path(os.path.realpath(resolved))
        elif resolved.parent.exists():
            check = Path(os.path.realpath(resolved.parent)) / resolved.name
        if not is_path_allowed(check, self.allow_roots):
            raise PermissionError(f"Path not allowed: {path}")
        # Cross-drive on Windows
        if os.name == "nt":
            root_drive = Path(self.allow_roots[0]).drive.lower()
            if check.drive.lower() != root_drive:
                raise PermissionError(f"Path outside workspace drive: {path}")
        return check

    def read(self, path: str, max_chars: int = 8000) -> str:
        target = self._resolve(path)
        text = target.read_text(encoding="utf-8", errors="replace")
        return redact_secrets(text)[:max_chars]

    def list_dir(self, path: str = ".", max_entries: int = 200) -> list[dict]:
        target = self._resolve(path)
        if not target.is_dir():
            raise PermissionError("not a directory")
        out: list[dict] = []
        for ent in sorted(target.iterdir(), key=lambda e: e.name)[:max_entries]:
            if not is_path_allowed(ent, self.allow_roots):
                continue
            out.append({"name": ent.name, "dir": ent.is_dir()})
        return out

    def search(self, query: str, glob: str = "**/*") -> list[dict]:
        if not query or len(query) > 500:
            raise PermissionError("invalid query")
        hits: list[dict] = []
        for root in self.allow_roots:
            for path in Path(root).glob(glob):
                if not path.is_file():
                    continue
                try:
                    if not is_path_allowed(path, self.allow_roots):
                        continue
                except OSError:
                    continue
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                if query in text:
                    hits.append({"path": str(path), "snippet": redact_secrets(text[:200])})
                if len(hits) >= 50:
                    return hits
        return hits

    def patch(self, path: str, content: str) -> None:
        """Write only when explicitly allowed — still root-bound + deny globs."""
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
