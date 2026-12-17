# Contributing to IncidentBrain

Thank you for contributing to **IncidentBrain**. Please follow the workflow and conventions below when submitting changes.

---

## Local Development Setup

1. Copy `.env.example` to `.env` and fill in your local credentials (`GROQ_API_KEY`, optional `GEMINI_API_KEY` / `GEMINI_API_KEY_2`). Never commit `.env` or real API keys.
2. Start PostgreSQL (`pgvector`) and Hindsight:
   ```powershell
   docker compose up -d postgres hindsight
   ```
3. Run backend tests:
   ```powershell
   cd backend
   uv sync --extra dev
   uv run --extra dev python -m pytest -v
   ```
4. Verify frontend typecheck and production build:
   ```powershell
   cd frontend
   npm ci
   npx tsc --noEmit
   npm run build
   ```

---

## Commit Message Guidelines

Use concise [Conventional Commits](https://www.conventionalcommits.org/):

- `feat(scope): short description` — new capability or endpoint
- `fix(scope): short description` — bug fix
- `docs: short description` — documentation or README updates
- `ci: short description` — GitHub Actions, CodeQL, or Dependabot configuration
- `test: short description` — new or updated tests
- `refactor(scope): short description` — code cleanup without behavior changes
- `chore: short description` — maintenance or dependency updates

Keep the subject line under 72 characters in imperative mood (e.g., `fix(band): prevent duplicate mention triggers`), and explain non-obvious context in the commit body when needed.

---

## Pull Request Process

1. Branch off `main` with a descriptive branch name (e.g., `fix/band-handoff-format`).
2. Ensure all backend `pytest` checks and frontend `next build` checks pass locally.
3. Fill out the pull request template checklist before requesting review.
4. Keep changes focused and preserve Memory Defense redaction, blast-radius allowlist checks, and multi-tenant RLS boundaries.
