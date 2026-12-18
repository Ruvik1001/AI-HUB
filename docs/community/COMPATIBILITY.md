# Compatibility policy (public)

1. **Single source of truth:** [HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json)  
2. **Matrix must match tested behavior** — see [releases/COMPATIBILITY_MATRIX.md](../releases/COMPATIBILITY_MATRIX.md) and Prompt 21 E2E report.  
3. Platform and IDE release independently under `/api/v1`.  
4. Unsupported combinations are refused with actionable diagnostics — not silent success.  
5. No claim of “works with every VS Code fork” — supported host is Code-OSS pin in the contract.

Russian: [COMPATIBILITY.ru.md](COMPATIBILITY.ru.md).
