from __future__ import annotations

from pathlib import Path

from ai_hub_privacy.redaction import is_path_allowed, redact_secrets


class LocalWorkspaceFS:
    def __init__(self, allow_roots: list[str]):
        self.allow_roots = [str(Path(r).resolve()) for r in allow_roots]

    def read(self, path: str, max_chars: int = 8000) -> str:
        if not is_path_allowed(path, self.allow_roots):
            raise PermissionError(f"Path not allowed: {path}")
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        return redact_secrets(text)[:max_chars]

    def search(self, query: str, glob: str = "**/*") -> list[dict]:
        hits: list[dict] = []
        for root in self.allow_roots:
            for path in Path(root).glob(glob):
                if not path.is_file():
                    continue
                if not is_path_allowed(path, self.allow_roots):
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
        if not is_path_allowed(path, self.allow_roots):
            raise PermissionError(f"Path not allowed: {path}")
        # Never write secrets patterns back unchecked — still block deny paths
        Path(path).write_text(content, encoding="utf-8")
