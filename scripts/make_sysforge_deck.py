import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "agents" / "src"))
from ai_hub_agents.doc_tool import _pptx_bytes

slides = [
    {
        "layout": "title",
        "title": "AI Hub в VS Code",
        "subtitle": "Установка расширения и подключение к Hub команды · SysForge",
    },
    {
        "layout": "bullets",
        "title": "Зачем это нужно",
        "bullets": [
            "Единый continuum: Web + Telegram + VS Code",
            "Код остаётся на ПК (privacy-first bridge)",
            "Чаты, prefs, Operator и local_* с рабочей машины",
            "Cost-first модели через ваш Hub, не чужой SaaS",
        ],
    },
    {
        "layout": "two_col",
        "title": "Что понадобится",
        "left": [
            "VS Code ≥ 1.90",
            "Node.js 20+ (для сборки)",
            "Доступ к репозиторию AI Hub",
        ],
        "right": [
            "URL Hub API (например :8100)",
            "JWT после входа в Web",
            "Открытая папка workspace",
        ],
    },
    {
        "layout": "section",
        "title": "Установка",
        "subtitle": "Расширение приватное: не ищем в Marketplace — ставим из репозитория / VSIX",
    },
    {
        "layout": "steps",
        "title": "Сборка из репозитория",
        "steps": [
            "Откройте apps/vscode-extension в терминале",
            "npm install",
            "npm run compile",
            "В VS Code: Extensions → … → Install from VSIX…",
            "Либо F5 (Run Extension) для отладки",
        ],
    },
    {
        "layout": "steps",
        "title": "Подключение к Hub",
        "steps": [
            "Settings → AI Hub Factory",
            "aihub.apiUrl = https://ваш-хост:8100",
            "Войдите в Web → скопируйте JWT",
            "aihub.token = ваш JWT",
            "Command Palette → AI Hub: Start PC Bridge",
        ],
    },
    {
        "layout": "bullets",
        "title": "Проверка, что всё живо",
        "bullets": [
            "AI Hub: Operator / status → PC bridge online",
            "AI Hub: Chat — ответ с usage footer",
            "В Telegram/Web тот же continuum (после /link)",
            "local_run / local_read работают из агента",
        ],
    },
    {
        "layout": "two_col",
        "title": "Полезные команды",
        "left": ["AI Hub: Chat", "AI Hub: Prefs", "AI Hub: Switch Chat"],
        "right": ["AI Hub: Usage", "AI Hub: Operator Mode", "AI Hub: Start PC Bridge"],
    },
    {
        "layout": "bullets",
        "title": "Если не подключается",
        "bullets": [
            "404/сеть: проверьте apiUrl и firewall :8100",
            "401: обновите JWT после логина в Web",
            "Bridge offline: Reload Window, pollJobs=true",
            "Windows/Linux: shell=auto (PowerShell / bash)",
        ],
    },
    {
        "layout": "closing",
        "title": "Готово к работе",
        "subtitle": "sysforge.ru  ·  help@sysforge.ru  ·  +7 (984) 458-48-71",
    },
]

out = Path(r"c:\Users\Victor\Downloads\AI_Hub_VS_Code_SysForge.pptx")
out.write_bytes(_pptx_bytes("AI Hub в VS Code", slides, theme={"brand": "sysforge"}))
print("wrote", out, out.stat().st_size)
