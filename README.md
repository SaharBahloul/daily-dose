# Daily Dose
*A little wiser, every day.*

React/TypeScript/Tailwind reading feed on Cloudflare Pages → Supabase published editions.
GitHub Actions → permitted RSS → Python filtering/ranking → one configured Gemini/Groq call → validation → draft → human review → shared publication.

## Current status
Deployment preparation, not a live service. No providers, sources, database or hosting accounts have been provisioned. No live generation has been performed. Seven sections, theme toggle, progress indicator, source links, archive and search are implemented. Accounts and a custom admin dashboard are deferred: Supabase Studio and protected manual workflows provide initial administration. Vocabulary search covers the latest 90 editions; full-history pagination is future work. No AI requests occur in the browser.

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

Code licensing: MIT is proposed, awaiting owner confirmation; see LICENSE. Third-party reporting, feed evidence, libraries and dependencies retain separate rights. No news text is seeded or relicensed by this repository.
