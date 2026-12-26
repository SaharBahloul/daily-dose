# Independent free scheduling fallback

## Why it is warranted

December 25 run history contains no morning preparation/publication events. Later delayed preparation was skipped by the old gate; manually rerunning Daily edition #72 at 09:04 UTC generated and delivered that day’s edition. Workflow enablement, main-branch presence and permissions were correct. The available API history cannot prove whether absent events were dropped, never emitted, or delayed internally. GitHub documents delayed/dropped schedule events under load. A second GitHub cron is not independent protection against that failure.

The current code removes restrictive gates and moves ticks away from the top of the hour. For an independent trigger, `infrastructure/scheduler/worker.mjs` runs a tiny Cloudflare Cron timer. The site stays on Pages, editions stay in Supabase, and generation stays in GitHub Actions.

## Activation status

**Implemented and tested, not deployed automatically.** This workspace has no Cloudflare API/OAuth deployment credentials or Wrangler login. No external credential has been created or copied. Do not treat this fallback as active until the deployment below and a live dispatch test succeed.

## Activate using Workers Free only

1. In the existing Cloudflare account, confirm **Workers Free**. Do not upgrade or enable paid services. The timer has no paid bindings or database, runs 48 tiny checks/day, and exposes no HTTP trigger.
2. In GitHub → Settings → Developer settings → Fine-grained personal access tokens, create an expiring token restricted to **SaharBahloul/daily-dose**. Grant **Actions: Read and write** only (metadata read is implicit). Set an expiry reminder and rotate before expiry. Never paste the token into chat, frontend settings, commits, or workflow logs.
3. On your computer, use Wrangler to log into that Cloudflare account, then from `infrastructure/scheduler/` run `npx wrangler secret put GITHUB_ACTIONS_TOKEN`. Paste the token only into the private prompt. This stores a Worker secret, not a repository file.
4. Review `wrangler.toml`, then run `npx wrangler deploy` while the account is still on Workers Free. Cron `23,53 * * * *` checks from 06:00 Paris until midnight; UTC/DST conversion is inside the Worker.
5. Inspect the Worker’s scheduled logs. With today’s complete edition live, expect `healthy: no dispatch or AI`. In a controlled missing-edition test or local mocked test, expect one workflow dispatch to **Morning freshness watchdog**, which handles database reuse, bounded generation, deployments and alerts. Run `node --test worker.test.mjs` locally for deterministic failure-path tests without editing live content.
6. Check Cron Triggers are enabled. Changes can take up to 15 minutes to propagate. A private token expiry or API error is logged with HTTP status only, never the token.

An external timer can recover missing GitHub *schedule* events, but cannot run a GitHub job while the Actions service/API is unavailable. Neither free platform provides an exact-minute publication SLA. Free quota exhaustion or editorial validation failures can still prevent publication; the prior valid edition stays available.

References: [GitHub schedule limitations](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), [Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/), [Workers Free limits](https://developers.cloudflare.com/workers/platform/limits/).
