# Editorial operations

The default daily pipeline collects the approved public feeds in `backend/config.json`, performs bounded public-source research, generates a shared edition, runs a separate content/source audit, validates every section and photograph, then publishes atomically. See [AUTOMATION.md](AUTOMATION.md) for exact coverage requirements and [PUBLIC_SOURCES.md](PUBLIC_SOURCES.md) for newsletter/social access limits. Collection is not restricted to the original NASA/Federal Reserve starter feeds.

## Morning publication and recovery

UTC cron ticks plus a Paris-time gate prepare audited private drafts at 06:00 and 06:30 Europe/Paris, then begin publication at 06:55 to allow deployment before the 07:00 reading deadline. Further checks/recovery run at 07:00, 07:30, 08:00 and 09:00, including DST. A separate UTC freshness watchdog checks actual public delivery around 07:17 and 09:17 Paris and dispatches the ordinary recovery workflow if stale and no generation is active. A healthy current edition needs no new AI call. GitHub can delay or miss schedules; these two workflows share the same platform and are not a publication-time guarantee.

Active claims and saved drafts are preserved. Failed claims and claims older than 25 minutes can be recovered after the 20-minute job timeout, using ownership-token comparisons. Each generation run permits at most four physical AI requests. Optional query-planner transients do not use a second request; mandatory content/source review is never skipped. Keep provider billing disabled and free-tier quotas configured. No paid fallback is enabled.

## Content, images and archives

The reader has five sections: World news, Startups, Trends & career choice, Vocabulary and Two Facts of the Day. Seven database categories are retained, grouping trends, career insights and any supported earnings item in the third reader section. Sources support all reported claims; retrieved quotations alone do not prove semantic entailment. Never pad short evidence or turn company/official announcements into established results.

Photographs are optional and never delay daily text publication. Any attached photograph must have checked licensing, attribution and a relevant subject. Related sector/technology/institution photos are labelled as context, with the photographer, source and license. See [PHOTOGRAPHS.md](PHOTOGRAPHS.md). Recent photo reuse, old startup developments, repeated facts/terms and unchanged section bodies are rejected. Vocabulary history includes previous revisions as well as visible archives; the searchable library uses public yearly snapshots.

## Failures and corrections

Check the Daily edition and Morning freshness watchdog workflow logs and diagnostic artifacts. Do not paste secrets or provider bodies into issues. A failed check preserves the last successful edition with its original date; yesterday must not be presented as today. Public delivery is verified against the actual Cloudflare index and immutable edition after the database save. Later recovery can repeat export or deployment without regenerating successful content.

Use the source/editorial and photo-review tools against an exact published revision for corrections; atomic refresh retains the previous version. Live rollback-only RPC tests and private disposable retry tests exercise persistence/recovery without changing public editions. Unit tests alone do not prove upstream availability, factual accuracy, scheduler delivery or capacity.

## Free publication alerts

The freshness watchdog checks the live five-section edition at approximately 07:17 Paris and hourly afterward through 23:17. If missing or the live check is unavailable, it creates one GitHub issue for the day mentioning @SaharBahloul. Repeated failures do not spam additional issues. When the complete edition is live, the issue receives a recovery mention and closes. Retry execution continues independently of notification delivery. No AI, email provider, or extra secret is needed. The issue contains only public operational status and links, never provider errors or credentials.

For email alerts, enable Email for participating/mentions at https://github.com/settings/notifications; enable On GitHub for inbox alerts. Delivery follows the account’s notification preferences. Test via Morning freshness watchdog → Run workflow → test_alert: true; the clearly marked test issue opens and closes without changing any edition or making AI calls. GitHub-wide outages or missed watchdog schedules can delay these alerts too.
