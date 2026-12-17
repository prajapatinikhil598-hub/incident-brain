## Summary
<!-- Briefly describe what this PR changes and why. -->

## Type of Change
- [ ] Bug fix (`fix:`)
- [ ] New feature (`feat:`)
- [ ] Documentation (`docs:`)
- [ ] CI / tooling (`ci:`, `chore:`)
- [ ] Tests (`test:`)

## Verification
- [ ] `cd backend && uv run --extra dev python -m pytest -v` passes
- [ ] `cd frontend && npx tsc --noEmit && npm run build` passes
- [ ] No secrets, `.env` values, or personal tokens are included in the diff
- [ ] Memory Defense / tenant isolation (`X-Org-ID` & Postgres RLS) remains intact
