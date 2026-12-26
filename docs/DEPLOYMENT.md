# Deploy using Cloudflare Pages + GitHub

## 1. Repository and CI
Use https://github.com/SaharBahloul/daily-dose. Commit these files at repository root. Review changes to main and require appropriate checks. Any repository rules must preserve the publishing bot’s ability to push generated public snapshots; verify this before enforcing them. Never expose credentials in issues, commits or screenshots. GitHub integration will rebuild the frontend on pushes; it does not run generation for visitors.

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

The reader fetches same-origin public snapshots; it needs no Supabase or AI credentials in Pages. Existing public `VITE_SUPABASE_*` variables are legacy and unused. Vite embeds any `VITE_` variables referenced by application code in public JavaScript. **Never put AI_API_KEY or SUPABASE_SERVICE_ROLE_KEY here.** Redeploy after changing build variables. Pages uses the committed npm lockfile. `_headers` supplies security headers; `_redirects` supports SPA routes. No Worker, Pages Function or Cloudflare API token is required for Git integration.

The initial build may show an honest empty state. That is not proof of a functioning content pipeline. Open the assigned HTTPS `pages.dev` address on mobile and desktop and check the developer console, archive, search, anchors, source links, theme and reading progress. Production URL is assigned by Cloudflare, not this documentation. A custom domain is optional; add only a domain you already own or explicitly approve purchasing.

## 4. AI provider, free quota and sources
Choose Gemini or Groq and explicitly select a model eligible for your account's free quota. Free eligibility, regional availability, quotas and retention terms can change: verify in the provider dashboard. Do not attach billing or enable paid fallback. The code never changes providers or models automatically. Configure `backend/config.json`; maximum four physical model requests per run, including research planning, generation, audit and a shared correction/transient retry allowance. Input is bounded in characters (a conservative byte/text budget, not an exact tokenizer count); provider output tokens are bounded. Usage is recorded as returned; monetary cost is not guessed.

Add approved feed objects to `sources`, for example this placeholder (not an active source):

```json
{"url":"https://YOUR_AUTHORIZED_FEED/rss","publisher":"Publisher","approved":true,"permission_note":"Document the applicable permission/terms and review date","primary":true,"reliability":1,"importance":0.8,"education":0.8}
```

Inspect each feed's usage terms. Configured feeds provide evidence; selected permitted public pages may be fetched with destination, robots and paywall checks. Private or paywalled articles are not bypassed. Feeds with too little evidence are skipped. Current news needs publication dates. Wikipedia's on-this-day adapter supplies historical reference candidates with explicit reference-check dates, rather than representing history as current news. Exactly two sourced facts are required for successful validation. Geographic diversity and semantic verification still require editorial review.

## 5. GitHub Actions configuration
Create repository environment `editorial`. Restrict the environment to deployments from the main branch. Leave manual approval disabled for unattended daily publication. Only maintainers who can manage secrets/workflows should have access. Optional manual approval during testing will hold scheduled publication until someone approves; do not enable it if you expect hands-off morning updates.

Add these environment secrets:
- SUPABASE_URL
- SUPABASE_SERVICE_ROLE_KEY
- AI_API_KEY

Add environment variables:
- AI_PROVIDER: `gemini` or `groq`
- AI_MODEL: explicit eligible model identifier
- SUPABASE_PUBLIC_KEY: public read-only key used for exporting published rows

Enable Actions and keep workflows on main. Preparation starts from 05:00 Europe/Paris; `.github/workflows/daily-edition.yml` uses off-hour UTC ticks at minutes 7 and 37, eligible from 06:00 Paris until midnight. `freshness-watchdog.yml` checks actual delivery at minutes 19 and 49 and dispatches recovery when stale. Both accept delayed executions and handle DST. The watchdog uses the existing `editorial` environment for the Supabase URL and public read-only key; it does not receive the service-role or AI key. Alerts begin after the 07:00 Paris deadline. Your computer need not run, and these workflows use only the built-in GitHub token. GitHub can still drop schedules; see [EXTERNAL_SCHEDULER.md](EXTERNAL_SCHEDULER.md) for the optional independent free timer and its activation requirements.

## 6. Daily automation and first live test
The daily workflow now runs `backend.automation`: retrieve broad fresh evidence, generate and audit with the selected model, validate dates/figures/coverage, attach licensed photos, save and auto-publish. Start with the **test_live** manual input to test real feeds and the model without changing public content. Inspect the workflow output and automation-result artifact. Publication is refused on failed quality gates or exhausted quota. At most four physical AI requests are permitted; there is no paid fallback.

See [AUTOMATION.md](AUTOMATION.md) for exact thresholds and remaining limits. Optional migration 002 enables a rolled-back production RPC transaction test; migration 003 enables atomic current-day replacements with private revision backups. Successful publishing runs verify the production index and edition body, and later recovery slots can retry a failed Pages deployment without new AI calls. The original manual publish_date option remains for deliberate draft review, but is no longer required for successful scheduled automated editions.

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
