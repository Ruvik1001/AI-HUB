## Summary

- Why this change exists (user/ops impact)
- Link Issues / Discussions

## Honesty checklist

- [ ] Does not claim GA/ready for features still `beta`/`experimental` in `docs/features.md`
- [ ] No secrets, real `instances/*`, or personal prompt dumps
- [ ] Docs EN/RU updated if user-facing behavior changed
- [ ] Migrations listed if schema changed (Alembic revision id)

## Test plan

- [ ] `uv run ruff check .`
- [ ] `uv run pytest` (note any intentional skips — none hidden)
- [ ] Web / extension checks if those trees changed
- [ ] Manual steps (if any)

## Risk

Action level / tenancy / secrets / production side effects? Rollback note?
