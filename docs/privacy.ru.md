# Privacy и VS Code bridge

Локальные файлы проекта остаются на машине пользователя. Hub по умолчанию не монтирует диск и не клонирует локальные деревья.

## Путь контекста

```mermaid
sequenceDiagram
  participant VS as VS_Code
  participant LB as Local_Bridge
  participant API as Hub_API
  participant LLM as LiteLLM
  VS->>LB: read/search/patch allowlisted paths
  LB-->>VS: snippets redacted
  VS->>API: question + minimal context
  API->>LLM: prompt without secrets
  Note over LB: .env pem secrets blocked
```

![VS Code privacy path](assets/vscode-privacy.svg)

## Политики

- `upload_mode`: `none` | `snippets` | `opt_in_memory`
- Игнор по умолчанию: `.env*`, `**/secrets/**`, `**/*.pem`, credential patterns
- Долговременная Memory из локального кода — только с явного согласия
- Preview «что уйдёт» перед первым запросом сессии
- Audit: факты disclosure (пути/размеры), не значения секретов

## Локальное исполнение (PC bridge)

- **Production:** только typed `local_exec` (каталог git/test/build/pkg). Free-form `local_run` shell выключен.
- Дочерние процессы — scrubbed env (без provider/SSH/cloud/CI секретов).
- Граница FS — workspace root (без UNC / symlink escape / cross-drive).
- Agent mode пишет в `.aihub/staging/` до Accept.
- Threat model: [security/LOCAL_EXECUTION_THREAT_MODEL.ru.md](security/LOCAL_EXECUTION_THREAT_MODEL.ru.md).

## Operator Mode

Не отключает изоляцию, правила секретов в Git и redaction local-bridge. Расширяет allowlist tools в рамках политики хаба.
