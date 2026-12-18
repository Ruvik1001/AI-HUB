"""Message craft-intent flags (deck/doc/code/explore/quality) — pure keyword heuristics."""

from __future__ import annotations

from dataclasses import dataclass

DECK_KEYS = (
    "презентац",
    "презу",
    "pptx",
    "слайд",
    "pitch",
    "presentation",
    "deck",
    "астра",
    "astra",
)
DOC_KEYS = (
    "документ",
    "документац",
    "тз",
    "спецификац",
    "readme",
    "отчёт",
    "отчет",
    "docx",
    "напиши файл",
    "markdown",
    "инструкц",
    "гост",
    "руководств",
    "методич",
    "оформи",
    "пояснительн",
)
CODE_KEYS = (
    "код",
    "code",
    "рефактор",
    "implement",
    "баг",
    "bugfix",
    "патч",
    "typescript",
    "python",
    "функци",
    "класс ",
    "api ",
    "endpoint",
    "найди",
    "репо",
    "репа",
    "файл",
    "where",
    "grep",
)
EXPLORE_KEYS = (
    "найди",
    "найти",
    "поищи",
    "где ",
    "где лежит",
    "where",
    "locate",
    "find ",
    "репо",
    "репа",
    "файл",
    "file",
    "композ",
    "compose",
    "docker-compose",
    "dockerfile",
    "конфиг",
    "config",
    "implement",
    "баг",
    "bug",
)
QUALITY_KEYS = (
    "постарайся",
    "качеств",
    "деловом",
    "как у",
    "астра",
    "astra",
    "gamma",
    "beautiful",
    "премиум",
    "production",
    "не говно",
    "нормальн",
    "logo",
    "лого",
    "бренд",
    "sysforge",
    "стилист",
)


@dataclass(frozen=True, slots=True)
class CraftIntent:
    is_deck: bool
    is_doc: bool
    is_code: bool
    is_explore: bool
    want_quality: bool

    def craft_mode(self, session_mode: str) -> bool:
        return self.is_deck or self.is_doc or (
            self.is_code
            and (session_mode in {"agent", "debug", "multitask"} or self.want_quality)
        )


def classify_craft_intent(message: str) -> CraftIntent:
    low = (message or "").lower()
    return CraftIntent(
        is_deck=any(k in low for k in DECK_KEYS),
        is_doc=any(k in low for k in DOC_KEYS),
        is_code=any(k in low for k in CODE_KEYS),
        is_explore=any(k in low for k in EXPLORE_KEYS),
        want_quality=any(k in low for k in QUALITY_KEYS),
    )
