# Editorial operations

The default daily pipeline collects the approved public feeds in `backend/config.json`, performs bounded public-source research, generates a shared edition, runs a separate content/source audit, validates every section and photograph, then publishes atomically. See [AUTOMATION.md](AUTOMATION.md) for exact coverage requirements and [PUBLIC_SOURCES.md](PUBLIC_SOURCES.md) for newsletter/social access limits. Collection is not restricted to the original NASA/Federal Reserve starter feeds.

## Morning publication and recovery

Preparation starts from 05:00 Paris; the publisher checks every 30 minutes from 06:00 Paris until midnight, targeting delivery before 07:00. The watchdog checks at minutes 19 and 49 and accepts any delayed execution after the local start time. All clocks use Europe/Paris including DST; no narrow minute windows or 08:30 recovery gap remain. Separate preparation/publication concurrency groups cannot displace each other. See [AUTOMATION.md](AUTOMATION.md) for precise UTC ticks and limits. GitHub may delay or drop events; an independent Workers Free fallback is deployed and its real scheduled GitHub dispatch was verified, as described in [EXTERNAL_SCHEDULER.md](EXTERNAL_SCHEDULER.md).

Active claims and saved drafts are preserved. Failed claims after a one-hour cooldown and claims older than 25 minutes can be recovered after the 20-minute job timeout, using ownership-token comparisons. Each generation run permits at most four physical AI requests. Optional query-planner transients do not use a second request; mandatory content/source review is never skipped. Keep provider billing disabled and free-tier quotas configured. No paid fallback is enabled.

## Content, images and archives

The reader has five sections: World news, Startups, Trends & career choice, Vocabulary and Two Facts of the Day. Seven database categories are retained, grouping trends, career insights and any supported earnings item in the third reader section. Sources support all reported claims; retrieved quotations alone do not prove semantic entailment. Never pad short evidence or turn company/official announcements into established results.

Photographs are optional and never delay daily text publication. Any attached photograph must have checked licensing, attribution and a relevant subject. Related sector/technology/institution photos are labelled as context, with the photographer, source and license. See [PHOTOGRAPHS.md](PHOTOGRAPHS.md). Recent photo reuse, old startup developments, repeated facts/terms and unchanged section bodies are rejected. Vocabulary history includes previous revisions as well as visible archives; the searchable library uses public yearly snapshots.

## Failures and corrections

Check the Daily edition and Morning freshness watchdog workflow logs and diagnostic artifacts. Do not paste secrets or provider bodies into issues. A failed check preserves the last successful edition with its original date; yesterday must not be presented as today. Public delivery is verified against the actual Cloudflare index and immutable edition after the database save. Later recovery can repeat export or deployment without regenerating successful content.

Use the source/editorial and photo-review tools against an exact published revision for corrections; atomic refresh retains the previous version. Live rollback-only RPC tests and private disposable retry tests exercise persistence/recovery without changing public editions. Unit tests alone do not prove upstream availability, factual accuracy, scheduler delivery or capacity.

## Free publication alerts

The freshness watchdog checks the live five-section edition at minutes 19 and 49 after the 07:00 Paris deadline until midnight. If missing or the live check is unavailable, it creates one GitHub issue for the day mentioning @SaharBahloul. Repeated failures do not spam additional issues. When the complete edition is live, the issue receives a recovery mention and closes. Retry execution continues independently of notification delivery. No AI, email provider, or extra secret is needed. The issue contains only public operational status and links, never provider errors or credentials.

For email alerts, enable Email for participating/mentions at https://github.com/settings/notifications; enable On GitHub for inbox alerts. Delivery follows the account’s notification preferences. Test via Morning freshness watchdog → Run workflow → test_alert: true; the clearly marked test issue opens and closes without changing any edition or making AI calls. GitHub-wide outages or missed watchdog schedules can delay these alerts too.
