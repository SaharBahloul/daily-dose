# Deploy using Cloudflare Pages + GitHub

## 1. Repository and CI
Use https://github.com/SaharBahloul/daily-dose. Commit these files at repository root. Protect main with pull-request review and require the Checks workflow. Never expose credentials in issues, commits or screenshots. GitHub integration will rebuild the frontend on pushes; it does not run generation for visitors.

## 2. Supabase Free project
Create a project on a suitable free plan; do not enable billing or paid add-ons. In SQL Editor execute `supabase/migrations/001_daily_dose.sql` once against a new database. Review schema before applying to an existing database. Find the project URL, public anon key and server service-role key in project settings.

RLS permits visitors to SELECT only published editions and their corrections. There are no public writes, accounts or generation endpoints. The service-role key bypasses RLS and belongs only in GitHub Secrets. Verify with the public key that drafts and logs return no rows and writes/RPC calls are denied before launch.

## 3. Cloudflare Pages Git integration
In Cloudflare create a **Pages** project and connect the GitHub repository. Authorize only this repository where possible. Use:

| Setting | Value |
| --- | --- |
| Production branch | main |
| Root directory | frontend |
| Framework preset | React (Vite) |
| Build command | npm run build |
| Output directory | dist |
| NODE_VERSION | 22 |
| VITE_SUPABASE_URL | Project URL |
| VITE_SUPABASE_ANON_KEY | Public anon key only |

Set these in production and preview build environments as appropriate. Preview builds should use a separate test database or the read-only public production key. Vite embeds VITE_ variables in public JavaScript. **Never put AI_API_KEY or SUPABASE_SERVICE_ROLE_KEY here.** Redeploy after changing build variables. Pages uses the committed npm lockfile. `_headers` supplies security headers; `_redirects` supports SPA routes. No Worker, Pages Function or Cloudflare API token is required for Git integration.

The initial build may show an honest empty state. That is not proof of a functioning content pipeline. Open the assigned HTTPS `pages.dev` address on mobile and desktop and check the developer console, archive, search, anchors, source links, theme and reading progress. Production URL is assigned by Cloudflare, not this documentation. A custom domain is optional; add only a domain you already own or explicitly approve purchasing.

## 4. AI provider, free quota and sources
Choose Gemini or Groq and explicitly select a model eligible for your account's free quota. Free eligibility, regional availability, quotas and retention terms can change: verify in the provider dashboard. Do not attach billing or enable paid fallback. The code never changes providers or models automatically. Configure `backend/config.json`; maximum four physical model requests per run, including research planning, generation, audit and a shared correction/transient retry allowance. Input is bounded in characters (a conservative byte/text budget, not an exact tokenizer count); provider output tokens are bounded. Usage is recorded as returned; monetary cost is not guessed.

Add approved feed objects to `sources`, for example this placeholder (not an active source):

```json
{"url":"https://YOUR_AUTHORIZED_FEED/rss","publisher":"Publisher","approved":true,"permission_note":"Document the applicable permission/terms and review date","primary":true,"reliability":1,"importance":0.8,"education":0.8}
```

Inspect each feed's usage terms. Only permitted feed descriptions are sent to the AI; full articles/paywalls are not fetched. Feeds with too little evidence are skipped. A source must include dated evidence; evergreen fact/reference adapters are not implemented, so choose permitted feeds containing adequate fact evidence or extend collection before expecting a complete draft. Exactly two sourced facts are required for successful validation. Geographic diversity and semantic verification still require editorial review.

## 5. GitHub Actions configuration
Create repository environment `editorial`. Where the GitHub plan supports it, require designated reviewers and restrict deployments to main. Only maintainers who can manage secrets/workflows should have access. Environment approval may hold the morning job until approved; this is intentional during quality testing.

Add these environment secrets:
- SUPABASE_URL
- SUPABASE_SERVICE_ROLE_KEY
- AI_API_KEY

Add environment variables:
- AI_PROVIDER: `gemini` or `groq`
- AI_MODEL: explicit eligible model identifier

Enable Actions. Workflow `.github/workflows/daily-edition.yml` runs at 07:00 Europe/Paris using timezone-aware scheduling, including DST; GitHub may delay or skip scheduled jobs under load. Keep workflows on the default branch. Check GitHub settings if scheduled workflows become inactive. Your computer need not be running. No GitHub PAT is needed by this workflow.

## 6. Daily automation and first live test
The daily workflow now runs `backend.automation`: retrieve broad fresh evidence, generate and audit with the selected model, validate dates/figures/coverage, attach licensed photos, save and auto-publish. Start with the **test_live** manual input to test real feeds and the model without changing public content. Inspect the workflow output and automation-result artifact. Publication is refused on failed quality gates or exhausted quota. At most four physical AI requests are permitted; there is no paid fallback.

See [AUTOMATION.md](AUTOMATION.md) for exact thresholds and remaining limits. Optional migration 002 enables a rolled-back production RPC transaction test. The original manual publish_date option remains for deliberate draft review, but is no longer required for successful scheduled automated editions.

## 7. Launch and maintenance checklist
- Complete operator identity/contact and final privacy/terms; retain the MIT code license and third-party attribution.
- Verify public RLS restrictions with actual anon credentials.
- Test quota failure: provider failure must leave the last published edition intact.
- Verify concurrent dispatches: only one claim per date is accepted.
- Check stale-date display and all source links.
- Enable GitHub workflow email notifications; inspect failures and Supabase logs.
- Review quotas regularly: Actions minutes, Pages builds/bandwidth, Supabase storage/egress and provider limits. Unlimited potential readers does not mean unlimited free infrastructure capacity.
- Supabase free projects may pause under inactivity; monitor availability. Export content/backups as appropriate to your plan.
- Rotate exposed keys immediately, rebuild if a public key changes, and audit dependencies.

Official references:
- https://developers.cloudflare.com/pages/configuration/build-configuration/
- https://developers.cloudflare.com/pages/framework-guides/deploy-a-vite3-project/
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- https://supabase.com/docs/guides/database/postgres/row-level-security
- https://ai.google.dev/gemini-api/docs/pricing
- https://console.groq.com/docs/rate-limits
