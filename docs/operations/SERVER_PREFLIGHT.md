# Server preflight

**English** | [Русский](SERVER_PREFLIGHT.ru.md)

Run before any server change. Record yes/no and versions only. Do not dump databases or print secrets.

```bash
./deploy/scripts/preflight.sh --instance myhub --target server --dry-run
```

Collect:

1. Hostname, OS, architecture, role (sanitized)
2. SSH connectivity without password echo
3. Disk / RAM / CPU
4. Docker Engine and Compose versions
5. Firewall reachability for 80/443 and SSH
6. Current Compose project inventory
7. Current `DEPLOYMENT_VERSION` and image digests
8. Database connectivity (`pg_isready`) without table dumps
9. Backup presence and last restore-drill evidence
10. Secret key presence (`set` / `placeholder` / `absent`)
11. Image availability by digest
12. Compatibility matrix vs contract versions

Stop if you find an unknown production database, missing backup, or data-loss risk. Do not run `docker compose down -v`.
