**Current text-first policy (24 December 2026):** prepare audited drafts privately at 06:00/06:30 Paris; start publication at 06:55 to allow deployment before 07:00. Photos are optional and are not on the publication path. A saved audited draft is published through the existing service-only RPC with zero new AI calls. Source/date/figure/structure checks remain mandatory.

# Daily automation

The Daily edition GitHub Actions workflow starts at 07:00 **Europe/Paris**, with automatic recovery slots at **07:30, 08:00 and 09:00** in the same timezone, including daylight-saving handling. GitHub scheduled jobs are best-effort: they may start late, and collection/generation takes additional time. This is not a promise that content is ready at precisely 07:00.

## Verified on 23 December 2026

- [Live retrieval/generation/photo test](https://github.com/SaharBahloul/daily-dose/actions/runs/51304754844) passed: 21 items across the five reader sections, seven licensed photographs, eight cited publishers, four world regions and two AI requests. It produced a validated preview; it did not replace an existing public edition.
- [Database publication transaction test](https://github.com/SaharBahloul/daily-dose/actions/runs/51305082219) passed with that validated payload: actual claim, save and publish functions succeeded, all test writes rolled back, and the published edition list remained unchanged. No AI requests were made by this test.
- [Duplicate-day check](https://github.com/SaharBahloul/daily-dose/actions/runs/51302795180) skipped the existing published date with no AI requests. [CI](https://github.com/SaharBahloul/daily-dose/actions/runs/51304745611) passed 39 Python tests and the frontend build.

These checks establish the tested pipeline path, not exhaustive internet coverage or a guarantee of error-free reporting. The configured source, quota and scheduling limitations below still apply. No paid service or paid fallback was activated.

## Pipeline

1. Check for an existing published Paris-date edition; duplicates make no AI requests.
2. Fetch the approved feeds in backend/config.json concurrently. RSS and Atom date formats are normalized, including EET/EEST. Skip failed feeds, missing dates, future publications and evidence older than seven days. World news must be dated today or yesterday. Full article retrieval is restricted to configured publisher hosts; excerpt-only feeds do not trigger article scraping.
3. Deduplicate titles/URLs, round-robin publishers and apply a bounded input budget. No single feed can occupy the entire input automatically. Feed membership is not proof of factual neutrality; official and investor claims must remain attributed.
4. Generate one shared JSON edition using the explicitly configured model. Discard structurally invalid, numerically unsupported, malformed or duplicate draft items before review. Run a separate evidence-audit pass against the same evidence, correcting/removing unsupported prose and replacing missing items from supported evidence. This uses the same provider; it is not an independent external fact-checker and does not prove truth. Invalid items are filtered again after review; no unsupported figure is rewritten into a guessed figure. All full-edition gates still apply after filtering.
5. Deterministic validation checks structure, exact source IDs/quotes, numeric-token evidence, dates, duplicates, minimum section coverage, regional diversity and vocabulary repetition. A published edition must have world news, startups, trends, career guidance, 5–8 vocabulary entries and exactly two facts. Earnings are optional when there is no suitable primary release. The reader groups these into the five requested sections.
6. Attach real context photos from a subject-matched, curated licensed library or Wikimedia Commons with machine-readable licensing. No AI-generated image URLs, source-page images of unknown rights, logos, cartoons or illustrations are used. Captions clearly distinguish context photos from the reported event/company. Photo availability does not block validated text publication: missing, repeated or mismatched photos are omitted rather than replaced with unrelated filler. No image bytes are stored in the repository.
7. Save a draft and immediately publish it with the existing service-only Supabase RPCs. Only public fields from published rows are exported to versioned Cloudflare assets. If generation, audit, photo selection, validation or publication fails, keep the previous published edition with its real date. A previously validated automated draft can resume publication on an explicit rerun without another AI request.

## Content targets and honest failure

Targets: 5–7 globally balanced news stories; about five startup developments in the previous seven dates; 2–3 trends and career insights; 5–8 words; exactly two facts. Sources should span regions and sectors, including beauty/media when supported. Hard minimums permit a smaller but genuinely sourced edition (five world stories, four startups, one trend and one career insight). The workflow never invents stories to satisfy a quota. Missing minimum coverage prevents publication, rather than filling the app with stale or fictional content. Human correction and source review remain important.

## Source configuration and rights

NASA is not in the recurring source list. Sources now include UN News, Global Voices, GOV.UK, UKRI, official monetary-policy sources, primary investor/accelerator announcements, and publisher-provided startup RSS excerpts from Wamda, Tech.eu and EU-Startups. Feed access and terms can change. RSS excerpts are evidence for original attributed factual explanations, not authorization to republish articles or images. Global Voices bylines/licenses and UKRI/GOV.UK attribution are preserved in the reader. UKRI adaptations are non-commercial CC BY-NC-SA; disable that source or obtain permission before monetizing the product. Third-party media is excluded.

## Free-tier budget

Use only an API key/project eligible for the provider's free quota, with billing disabled by the owner. The application cannot determine or enforce the billing status of a provider account. There is no paid fallback, provider switching, additional paid API or per-reader AI call. At most four physical AI requests per workflow run: research planning, generation, evidence audit, and one shared allowance for either a deterministic-error correction or a temporary 502/503/504 retry. Quota/429 errors do not retry. The workflow duration and input/output sizes are bounded. The selected model's actual availability, region and free quota are controlled by the provider.

## Test and monitoring

Actions → Daily edition → Run workflow → check `test_live`. This uses current feeds, real Gemini generation, the evidence audit, validation and photo lookup, but does not reserve a date or modify public editions. A successful run exports automation-result.json with the validated edition and token metadata, without raw source bodies or secrets. Unit tests cover section completeness, regional diversity, unsupported numbers, duplicate vocabulary, URL safety, feed failure, quota/audit failure and photo attachment.

A successful preview test is not a successful live save/publish test. Existing RPC save/publication was exercised for the first editions. To test those production functions together without changing public data, apply migration 002, then run the workflow with `verify_test_run` set to the successful live-test run ID. It downloads that run’s validated artifact and tests persistence with no further AI requests. Alternatively run `python -m backend.automation --test-live --test-persistence` in the editorial environment. The database test uses a subtransaction that rolls back all test rows before returning, so no fabricated public edition is left behind.

Scheduled workflows require an active default branch, GitHub Actions enabled and the configured editorial secrets/variables. Environment approval rules can hold scheduled runs. Public repositories with inactivity may have schedules disabled by GitHub; monitor workflow notifications and re-enable deliberately. Free Supabase projects can pause and quotas can restrict service. These conditions must not be hidden by displaying yesterday's edition as today's.

## Vocabulary library

The reader loads the cumulative vocabulary archive on demand in paginated requests rather than limiting the library to the first 90 editions. Search and category filters are available. Definition, French translation, original example and usage context are displayed, with related terms/common mistakes when supplied. Generation receives recent vocabulary history to discourage unnecessary repetition.

Daily facts also retrieve Wikimedia’s On This Day references for the Paris calendar date, with Wikipedia contributor and CC BY-SA attribution. These are secondary historical references, not breaking news or primary museum records. The retrieval date is labelled reference_checked and does not replace the event’s historical year. This broadens history, culture, architecture and science coverage without implying access to every fact on the internet.

The configured model was changed explicitly to `gemini-3.1-flash-lite` for lower generation latency using the free quota shown in the owner’s dashboard. This is a fixed environment setting, not a runtime model fallback.

To rerun after a real failed current-day generation, select retry_failed in the manual workflow. This clears only a failed slot, never a published edition or active reservation. A manual retry can consume additional free quota; it remains capped per run and stops on quota errors. Scheduled runs do not silently repeat a failed date in a loop.

Structured generation uses short quotation indices. Local validation restricts source IDs and quotation indices to retrieved evidence and resolves them to exact excerpts. A separate evidence audit remains mandatory. The input budget reserves room for these citation choices and for a complete corrected edition; validation never accepts a paraphrased quotation as an exact source excerpt. Proof excerpts are removed from the public article payload after validation; source references and original explanations remain visible.

## Coverage limits

The model input reserves two distinct historical reference candidates and clips each retrieved article body to at most 3,500 characters before applying the total input budget. This improves reference variety and prevents long pages from crowding all other sources out; it does not mean every retrieved article is read in full.

Input sizing includes the prepared quotation choices. The configured per-request caps are 160,000 input characters and 16,000 output tokens, with space reserved for the subsequent audit/correction draft. Provider token quotas still apply and a quota error stops the run. Section-specific output schemas omit vocabulary-only fields from news articles, reducing wasted output.

French accents can be generated as named HTML entities and are decoded to proper Unicode text. Validation rejects null characters, unpaired surrogates and replacement characters before publishing or testing database persistence. A successful JSON parse alone is not sufficient for PostgreSQL JSONB storage.

Public excerpt-only international feeds also include BBC World, Le Monde International and France 24 English. They are read as discovery/evidence inputs with attribution; full articles, publisher images and paywalled pages are not retrieved or republished. Excerpts may be insufficient to substantiate a comprehensive explanation; generation must omit unsupported detail.

When Commons search is unavailable, photo lookup can use a directly matching Wikipedia subject page and then verify the exact file through Commons image metadata. A small subject/topic mapping supports relevant named subjects, places and equipment. This fallback does not assume Wikipedia's text license applies to its images: each photograph still needs its own accepted license, author, Commons source page and reachable image URL. Paintings, diagrams, logos and other non-photographic results are excluded. Historical and location photographs remain explicitly labelled as context.

The model does not browse the whole internet. Only the configured retrieval code supplies evidence. Google Search/News, LinkedIn, X and arbitrary Substack newsletters are not integrated. A public newsletter can be added as a configured feed after checking availability and reuse terms; that does not grant access to other newsletters or private posts. Social posts can identify leads but do not by themselves establish a claim. This finite feed selection cannot guarantee comprehensive global news coverage. Daily facts currently draw partly on dated historical references and are not an exhaustive fact discovery service.

## Public delivery and current-day refresh

The reader loads same-origin public snapshots, polls the edition index every five minutes and checks again on window focus. It loads archive editions and vocabulary only when requested. Reading time counts the displayed edition text; each section has its own generation timestamp. This removes per-reader database and AI traffic. Cloudflare caching improves burst handling, but free-plan limits still apply.

A current-day replacement requires migration `003_atomic_refresh.sql`. The `refresh_today` workflow input generates and atomically replaces today's edition while preserving the prior revision privately. A successful `test_live` artifact can be published through `publish_test_run` within six hours, without further AI calls; provenance, date and base publication timestamp are checked. The private rollback test exercises the same database replacement without changing public rows.

Public search is bounded and may be rate limited. Search-index timestamps are not publication evidence. The pipeline follows only approved public hosts and respects robots/paywall restrictions. It cannot see all news, private LinkedIn/X content, or every Substack post. HugoDécrypte's public source links are discovery leads, not copied scripts or automatic endorsements.

Freshness gates reject previously published fact references, previously taught vocabulary, repeated startup developments, unchanged section bodies and photos used within the recent window. Every nonempty section must pass before publication. The reader never adds legacy fallback photos to an edition that has none.

## Automatic morning recovery

Each scheduled slot runs the same retrieval, generation, evidence audit and validation path with retry recovery enabled. A failed reservation can be reclaimed; a runner killed by the 20-minute Actions timeout leaves a reservation that can be recovered only after 25 minutes. Recovery compares the date, status and ownership token before deletion, so a newer reservation cannot be erased. Saved drafts and active work are preserved. A validated automated draft can resume publication without another model request.

Once today's edition is published, later slots make no AI calls and do not replace its facts or photos. They still rebuild public snapshots idempotently, which recovers an earlier database-publication success followed by a failed export or Git push. Identical snapshots do not create another Pages deployment. The four primary Paris slots are backed by two ordinary UTC-watchdog checks of actual public delivery. Each generation attempt is capped at four physical AI requests; watchdog/manual recoveries can consume additional free-tier quota. No paid fallback or new service is enabled, and quota errors never trigger an immediate request loop. The existing provider account must remain on its free tier.

Every retry retains the same coverage, freshness, source, numerical and evidence-audit gates. It never lowers requirements just to get a green run. Automated evidence checks do not establish perfect factual accuracy; corrections and source review remain necessary for public reporting. If every attempt fails, the last successful edition retains its original date and publication timestamp. GitHub scheduling and upstream availability remain best-effort.

For a live recovery check, run the workflow with `verify_retries`: it creates only private, far-future disposable generation-log rows, verifies that active work is preserved, recovers an expired reservation and two failed attempts, checks that new claims succeed, then deletes its own test rows. It makes no AI requests and does not create or publish editions.

## Verify production delivery

A successful database save is followed by public export and an actual production check: `/data/index.json` and its immutable edition must match the expected date, path and publication timestamp. The workflow waits up to four minutes for delivery. If a later recovery slot finds committed data missing from production and no Pages build running, it makes one empty deployment commit to retry Cloudflare without regenerating content. Primary recovery slots and the separate freshness watchdog bound these automatic checks; no Cloudflare API token or paid service is added. This does not repair incorrect Cloudflare account configuration or guarantee provider uptime.

## Public platform sources

See [PUBLIC_SOURCES.md](PUBLIC_SOURCES.md) for Substack public feeds and LinkedIn/X-linked discovery. Every scheduled generation and recovery attempt uses the same content/source audit and newsletter corroboration rules. Direct social post content is never inferred from an unread permalink. `verify_public_sources` tests real public retrieval and AI source-scope review without publishing or writing the database.

## Missed-trigger detection

The primary workflow uses UTC cron ticks covering both Paris offsets; `backend.schedule_gate` admits the Paris 07:00, 07:30, 08:00 and 09:00 windows and skips early/extra DST ticks. Manual recovery remains available outside those windows. The separate `freshness-watchdog.yml` uses non-hour-boundary UTC ticks, checking around 07:17 and 09:17 Paris. It requires today’s actual public index and immutable edition, complete section coverage and every news/startup photo; an index timestamp alone is insufficient. If stale and no primary run is active, it dispatches `retry_failed=true` to the normal guarded workflow. It has no Gemini/Supabase secrets and makes no AI requests itself. Both schedules still share GitHub’s scheduling service.

On 24 December 2026 the configured timezone schedules produced no morning run records. Configuration being active had not demonstrated a future timer firing. The first manual recovery also failed on stale reporting and previously taught terms, after a transient planner retry consumed its correction budget. Stale world reports are now excluded before drafting, all historical term keys are supplied to the AI, eight vocabulary candidates provide filtering headroom, and optional planner transients no longer consume a retry reserved for generation/audit. Coverage and factual gates were retained.

Optional photographs run separately at 07:20, 08:20 and 09:20 Europe/Paris. This job uses available licensed cached photographs, skips unavailable images, and preserves audited text. It makes no AI calls. Missing photos never block the morning publication. GitHub scheduled runs are best effort and can be delayed; recovery jobs check freshness automatically.

Recovery continues hourly after 09:00 through 23:00 Paris, with independent freshness checks at 17 minutes past each hour. Existing complete current-day editions cause a no-op with zero AI calls. Attempts remain bounded by the existing four-call per-run budget and provider free-tier quotas; no paid fallback or billing is enabled. At midnight, recovery targets the new day instead of publishing yesterday as today. Provider quota exhaustion may prevent successful publication despite retries.
