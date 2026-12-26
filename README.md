# Daily Dose
*A little wiser, every day.*

React/TypeScript reading feed on Cloudflare Pages → public CDN snapshots exported from published Supabase editions.
GitHub Actions → public feeds and bounded AI-directed discovery → Python filtering/ranking → shared generation and evidence audit → validation → atomic publication → public CDN export.

## Automation and status
The workflow targets publication before 07:00 Europe/Paris, preparing from 05:00 and checking publication/recovery every 30 minutes from 06:00 until midnight: broad source retrieval, one shared generation plus an evidence-audit pass, deterministic validation and automatic text publication. Licensed photos are optional and added separately. No NASA feed, paid fallback or per-reader generation. Failure preserves the dated last successful edition. A verified Workers Free timer independently checks every 30 minutes and dispatches recovery if GitHub misses a schedule. Free quotas, source availability and GitHub API availability still apply.

Read [automation and testing details](docs/AUTOMATION.md) for precise quality gates, limitations and the live-test option. The user-facing sections remain World news, Startups, Trends & career choice, Vocabulary and Two Facts of the Day. The vocabulary library searches and filters the cumulative archive. Accounts remain deferred.

## Local development
Node 22 and Python 3.12+ recommended.

```sh
cd frontend
npm ci
cp ../.env.example .env.local
# Edit only the two VITE_ values for the frontend.
npm run dev
```

```sh
python -m unittest discover -s tests -v
cd frontend
npm run build
```

Read [deployment instructions](docs/DEPLOYMENT.md), [architecture](docs/ARCHITECTURE.md), and [editorial operations](docs/OPERATIONS.md).

Original application code is licensed under [MIT](LICENSE). Reporting, reference adaptations, photos and dependencies retain their separate rights and credits; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Published editions link directly to their sources and image licenses.

Public Substack excerpts and LinkedIn/X-linked discovery are configured with mandatory corroboration and source-scope checks; see [PUBLIC_SOURCES.md](docs/PUBLIC_SOURCES.md). This does not provide direct social timeline access.
