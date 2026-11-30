# Contributing

```bash
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run pyright
cd ui && npm ci && npm test && npm run typecheck && npm run build
uv run mkdocs serve
```

Work on a branch, write tests first, open a PR, wait for green CI and **rebase-merge**
(no merge commits, no squash). Use conventional commits (`feat:`, `fix:`, `docs:`, …):
release-please builds releases and the changelog from them.

See `AGENTS.md` in the repository for the architecture map and the invariants.
