# Daily Dose launch review — 23 December 2026

Live application: https://daily-dose-heh.pages.dev. Publisher: Sahar Bahloul. Public non-sensitive contact uses the repository; no email address has been supplied.

## Live functionality

Desktop (1440px) and mobile (390px) browser checks passed with no page errors or horizontal document overflow:

| Section | Published items |
| --- | ---: |
| World news | 5 |
| Startups | 4 |
| Trends & career choice | 4 |
| Vocabulary | 5 |
| Two Facts of the Day | 2 |

All four current licensed photographs loaded on both viewport sizes. Captions distinguish the named object from contextual places/equipment; the app does not imply that an IBM machine is Qilimanjaro's hardware or that a Puno landscape shows a mudslide. Not every article has a suitable licensed photograph.

Archive selection, dated permalinks, search, vocabulary/category filters and dark mode worked. An invalid archive now shows an unavailable-edition message instead of silently displaying another date. Browser-fixture checks confirmed both five-minute polling and focus refresh load a changed edition automatically. Publication dates and calculated reading time remain dynamic.

## AI and sources

Yes, the published edition was generated with real Gemini API requests: `gemini-3.1-flash-lite`, with three requests for research planning, shared generation and a separate evidence audit. Provider usage metadata is recorded in the artifact from [successful live generation](https://github.com/SaharBahloul/daily-dose/actions/runs/51363811780). The audit uses the same model/provider; it is not an independent external fact-checking service.

The edition cites twelve distinct source URLs. The source-access check received responses for all twelve, but two Le Monde pages returned a client challenge to the automated HTTP client. Access to their full text must not be claimed from that check. The pipeline also has dated feed evidence. No paywall or private-account access was bypassed.

AI-directed public search ran, but accepted zero additional pages in that successful run; one search was rate limited. The edition relies on retrieved configured feeds and historical references, not on a claim that the model read the entire web, LinkedIn, X or private Substack posts.

Source review identified overconfident wording. [Six corrections](../backend/editorial-review.json) were [published atomically](https://github.com/SaharBahloul/daily-dose/actions/runs/51384340992), including a direct Guinea coup reference, a precise helmet category, first-close/debt-conversion wording and removal of unsupported hiring/climate explanations. The earlier revision was retained privately and a public correction notice accompanies the edition. This review was performed by the AI assistant; no human editorial sign-off is asserted.

## Security and licensing

- Public Supabase-key checks returned no drafts and denied access to generation logs, revision backups and the privileged generation RPC. The checks made no public content changes.
- Browser sessions made zero Supabase or AI-provider requests. Backend keys are not needed by the reader. Public snapshots exclude private tokens, raw evidence and logs.
- HTTPS, CSP, script-attribute blocking, frame denial, MIME-sniffing protection and restricted browser capabilities were confirmed on live responses. External links and snapshot structures now receive runtime validation; React renders article content as text.
- The dependency audit reported zero known npm vulnerabilities. Dependency alerts, security-update pull requests, secret scanning, push protection and private vulnerability reporting are enabled. Default workflow tokens have read access and cannot approve pull requests. Editorial environment deployments are restricted to `main`, with no manual-review gate for scheduled jobs.
- [MIT](../LICENSE) covers original code and names Sahar Bahloul. [Content licenses](../CONTENT_LICENSES.md), image credits, source-specific adaptation licenses and full dependency notices remain separate. Required adaptation/modification notices are displayed. A licensing inventory is not a legal clearance of every third-party work.

## Automation and delivery

The workflow is active: 07:00 Europe/Paris, then 07:30, 08:00 and 09:00 recovery slots. Every attempt keeps all content gates; success stops later AI generation. Active reservations are protected, failed/expired reservations can be recovered, and the last dated edition remains available if all attempts fail.

[Live reservation recovery](https://github.com/SaharBahloul/daily-dose/actions/runs/51375880668) passed using private disposable records and zero AI calls. [Production recovery/delivery verification](https://github.com/SaharBahloul/daily-dose/actions/runs/51385944536) passed: today's edition was not regenerated and the actual production index and full immutable JSON body matched the expected publication. A later recovery can retry a failed Pages deployment without new AI requests. Tomorrow's scheduled execution cannot be observed in advance; GitHub and upstream services remain best-effort.

## Capacity and test scope

The reader serves public static assets from Cloudflare rather than issuing database queries or model requests per visitor. Live edition assets use a one-year immutable cache; the index uses a 60-second cache. A bounded localhost static-delivery smoke test completed 64 requests at concurrency eight with no failures. This is not a distributed load test or a guarantee of unlimited capacity.

66 Python tests and nine frontend data tests passed, along with production builds, desktop/mobile browser checks and live recovery/delivery checks. No paid service or paid fallback was activated. Free quotas, third-party photo hosting and provider outages can still affect availability.

Account multi-factor authentication could not be verified from the available account APIs. The owner must secure GitHub, Cloudflare, Supabase and the AI-provider account. No review can promise that an app cannot be hacked or that AI-assisted reporting never contains an error.
