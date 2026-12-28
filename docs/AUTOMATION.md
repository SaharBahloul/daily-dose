# Daily publication and recovery

The target is a complete validated edition before 07:00 Europe/Paris. UTC timers are converted with `ZoneInfo("Europe/Paris")`; winter/summer and DST changes use the same local start times. GitHub schedules are best effort, not a deadline guarantee.

## Timers and delayed executions

- Preparation: UTC `11,41 3,4 * * *`, eligible from 05:00 Paris. It saves an audited private draft. A delayed preparation tick remains eligible for the rest of the Paris day.
- Publication/recovery: UTC `7,37 * * * *`, eligible from 06:00 Paris until midnight. No minute windows, 08:30 gap, or upper-hour rejection. This allows delivery before 07:00 while accepting late ticks.
- Watchdog: UTC `19,49 * * * *`, eligible from 06:00 Paris until midnight. It checks the actual public index and edition, and dispatches recovery if missing.
- Optional photos remain separate. Missing photographs never delay text publication.

After midnight a delayed run operates on the new current Paris date; it never labels yesterday as today. Every skipped start, duplicate, active claim, cooldown and deployment budget has an explicit reason in logs.

Preparation and publication have different workflow concurrency groups, so neither can replace the other’s pending execution. Database claim tokens and the unique edition date remain the authority for preventing duplicate generation. An active reservation is not cleared; failed/expired reservations use compare-and-delete. Jobs time out after 20 minutes and abandoned reservations become recoverable after 25 minutes.

## Idempotence and cost limits

1. Read published editions first. An existing current-day edition causes zero AI calls.
2. Reuse an existing audited current-day draft before acquiring a generation reservation or calling AI. The existing six-hour freshness limit and completed-audit requirement remain enforced; an expired or unaudited draft is preserved and fails explicitly instead of bypassing validation.
3. The optional search planner is limited to 45 seconds with no immediate retry; network timeouts continue configured public-source retrieval, while quota exhaustion remains fatal. Only a missing edition/draft and successfully acquired database reservation may generate. All source, date, figure, section, freshness and separate evidence-audit checks remain mandatory. Startup development dates must fall within the previous seven calendar dates; recently published annual recaps cannot relabel old events as current.
4. Failed generation waits 28 minutes before 09:00 Paris, 60 minutes until noon and 180 minutes afterwards (always 180 after a provider quota error) for all automatic attempts; an explicit owner-initiated manual retry can bypass it once for incident verification while retaining the lock and four-call cap; requests remain capped at four physical AI calls per run, including transient retries. No paid fallback or billing change is made. Existing provider free quotas still apply.
5. A database-published edition that is absent from Cloudflare triggers **export-only** recovery using a public read-only database check. It never regenerates the text.
6. Export refuses to replace CDN files if no complete current-day edition exists. Delivery verification requires the current Paris date, all five reader sections, matching publication timestamp, immutable URL and exact exported body. A green run serving yesterday is not success.
7. A failed/missing Pages build can receive an empty deployment-retry commit without new content or AI calls. A build active for less than 20 minutes is allowed to finish. Empty retry commits are capped at three per Paris day to protect free Pages build quotas. The initial data publication is separate.

The previous valid edition and its date remain available on failures. Source checking cannot guarantee every factual claim or guarantee upstream availability.

## Alerts

The watchdog sends a deduplicated GitHub issue @mention after the 07:00 Paris deadline when the complete current edition is not confirmed live. It sends a recovery comment and closes the issue once current content is delivered. Before 07:00 it logs that the deadline has not passed. Retries continue independently of alert delivery. Enable participating/@mention email in GitHub settings for email delivery. No raw provider responses or keys are included in issues.

## Verification

CI runs backend tests, the external-timer tests, frontend tests, dependency audit and production build. Tests cover delayed ticks, winter/summer/DST, prepared/missing/published/failed states, active and expired claims, cooldowns, stale workflow runs, deployment failures/budgets, real CDN comparisons, duplicate suppression and alerts. `verify_retries=true` runs private disposable reservation checks; it changes no public edition and calls no AI. Actual generation remains subject to real evidence and quality gates.

## Independent scheduling fallback

See [EXTERNAL_SCHEDULER.md](EXTERNAL_SCHEDULER.md). A small Workers Free timer is deployed and verified under `infrastructure/scheduler/`; it checks public delivery and can dispatch the existing watchdog if GitHub drops scheduled events. It does not host or generate the application. It uses the owner’s Cloudflare account and a repository-scoped GitHub Actions token stored as an encrypted Worker secret. **Activation and a real read-only Cloudflare → GitHub dispatch test passed on December 26, 2026.** Renew the token before its GitHub expiry. GitHub’s workflow-dispatch API must still be available; neither timer provides an exact-time SLA.

## Partial editions and top-ups

A full edition is always attempted first, including its one bounded correction. If a quota is still missed, every item that passed the citation, number, date, freshness and separate audit checks is published, provided each of the five reader sections has content (at least 3 news from 2 regions, 2 startups, 1 trend or career item, 3 words, 1 fact, 10 items in total). Below that, nothing is published and the previous edition stays online.

While a partial edition is live, the watchdog dispatches the normal workflow for up to four hours. It searches only for additions to the short sections, audits them, keeps the live text unchanged and publishes through the revision-preserving refresh RPC. A failed or empty top-up leaves the live edition as it is.

## Editorial preferences that never block

After the audit, Startup Radar items that are not a company's own funding, product, deal or expansion are removed, but never below the partial-edition floor of two. If at least three news, startup, trend or career texts are much shorter than their sources allow, one spare AI request may lengthen them. The longer version must pass every check; any error or weaker result keeps the already valid edition. Sources that only provide a short public excerpt keep a short text.

## Photographs

After each successful publication, an isolated job asks the optional photo workflow to run. It uses the private photo subject written with each article, then a neutral place or sector subject, and searches Wikipedia, Wikimedia Commons and Openverse for at most six minutes. Only licensed, relevant, non-graphic and recently unused photographs are added. Text is never changed, no AI request is made, and articles without a suitable photograph stay without one.
