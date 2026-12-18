# Локальное исполнение / PC bridge — threat model

**Статус:** beta hardening (Prompt 05). В production profile **нет** пути произвольного host shell.

## Активы

Workstation разработчика, явно прикреплённый workspace, Hub device jobs, extension + local-bridge.

## Угрозы и контроли (кратко)

| Угроза | Контроль |
|--------|----------|
| Инъекция через shell-string | Typed `local_exec`; free-form shell выключен в production |
| Утечка env-секретов | Allowlist env scrub |
| Path escape / UNC / symlink | `resolveInWorkspace` / `LocalWorkspaceFS` |
| Скрытая запись в working tree | Staging `.aihub/staging/` + Accept/Reject |
| Обход confirmation | Modal в VS Code на high-risk и interactive shell |
| Unknown messages / replay | Protocol v + size limit; HMAC token + nonce |

## Для оператора

Оставляйте `aihub.executionProfile=production`. Не включайте `allowTrustedShell` без необходимости. Смотрите diff перед Accept.

Полная англ. версия: [LOCAL_EXECUTION_THREAT_MODEL.md](LOCAL_EXECUTION_THREAT_MODEL.md).
