# Public newsletters and social-linked discovery

Daily Dose uses free public sources. No Substack subscription, LinkedIn account, X API key, browser session, scraping proxy or paid search service is added.

| Platform | Implemented mode | Boundaries |
| --- | --- | --- |
| Substack | Public RSS excerpts from One Useful Thing, Understanding AI and The Pragmatic Engineer, with author, title, source URL and publication date | Commentary/analysis; never sole evidence for a published claim. No subscriber feeds, paywall-marked text or copied thumbnails. |
| LinkedIn | Targeted discovery of permitted reporting about public LinkedIn announcements; public post permalinks cited inside retrieved publisher material | No profile/timeline scraping or logged-in access. The post itself is not fetched or independently verified. |
| X/Twitter | Targeted discovery of permitted reporting about public X announcements; public status permalinks cited inside retrieved publisher material | No paid REST API, private feeds, unofficial mirrors, post-body scraping or embedded tracking widgets. |

A public post URL is a lead, not evidence that Daily Dose read or verified the post. AI receives only retrieved publisher/newsletter evidence and clearly labelled references. Public post links are displayed as **Post linked by [publisher]**, with an explanatory tooltip. Images continue to come from separately licensed sources, not social screenshots or newsletter thumbnails.

## Daily source and content review

Python checks publication dates, URLs, source scope, author availability and duplicate history. Newsletter excerpts marked `requires_corroboration` must be paired with another separately retrieved publisher; the same publisher under a different URL and two uncorroborated newsletters do not qualify. The model must also assess whether that additional source actually supports the claim, rather than merely attaching an unrelated citation.

Gemini writes the edition and performs a separate source/content audit covering claims, figures, dates, source identity, independence, commentary versus reporting and unread/private material. A bounded correction uses the full audit again. Audit failure or inadequate evidence blocks publication. Automatic publication, resuming a saved draft and publishing a new validated preview require a completed audit receipt for the current public-source policy. Older drafts are not silently treated as having passed new source checks. Core news/startup reporting is reserved space before newsletter commentary in the input budget. Existing section-completeness and repetition checks remain unchanged.

One shared daily generation remains capped at four physical model requests. Public discovery is capped at five serial GDELT queries per attempt, reserving two queries for LinkedIn/X-related reporting. A rate limit stops further search requests for that attempt. Missing results are logged and skipped; they do not justify inventing a social post or bypassing access controls. Every platform is not guaranteed to appear in every edition.

## Live verification

The `verify_public_sources` workflow input reads current public feeds, runs bounded public discovery and makes a real AI source-scope review of a small evidence sample. It verifies that the AI retains the newsletter corroboration requirement and does not claim to verify unread posts. Its artifact contains public source metadata and review results, not raw article bodies. It performs no database writes or edition publication. This is an integration/source-policy test, not a complete edition generation or proof that every source claim is true.

## Licensing and platform access

Public availability is not a blanket republication license. Newsletter authors retain their rights; Daily Dose credits the author/publication and uses original factual explanations within the retrieved excerpt's scope. Platform links do not relicense LinkedIn/X post content. Publisher and Creative Commons attribution remain separate from the application's MIT license.

- [Substack's public RSS documentation](https://support.substack.com/hc/en-us/articles/360038239391-Is-there-an-RSS-feed-for-my-publication)
- [LinkedIn's automated-access policy](https://www.linkedin.com/help/linkedin/answer/a1341387/prohibited-software-and-extensions)
- [X API access and pricing](https://docs.x.com/overview)

Full direct LinkedIn/X timeline ingestion is outside this free public-source implementation. Broader direct access would require a separately authorized and supported integration; no paid service has been activated.

## Verified deployment — 23 December 2026

[The live source-scope test passed](https://github.com/SaharBahloul/daily-dose/actions/runs/51423748355): five recent public newsletter excerpts across the three configured publications, three publisher-linked X references and six source reviews using two real Gemini requests. It found zero eligible LinkedIn references in that run. GDELT returned HTTP 429 on the first targeted search; the remaining searches were skipped rather than bypassing the rate limit. Thus, LinkedIn discovery is configured, not a claim that LinkedIn content was retrieved successfully today.

The test read no LinkedIn/X post bodies, wrote no database rows and published no edition. An isolated browser fixture confirmed newsletter author credits and both kinds of public-post link labels, with zero requests to LinkedIn/X and no page errors. 81 backend tests and ten frontend data tests passed, including missing corroboration, same-publisher aliases, paid-preview rejection, mandatory audit receipts and safe public export. A successful source-scope test does not certify every future article; the full daily edition must still pass its own content/source audit and publication gates.

For adequate corroboration, the researcher follows a bounded number of newsletter links to approved original public research/company sources, subject to robots/paywall and destination checks. Older research is labelled as background/reference evidence and cannot qualify as fresh world/startup reporting. Social platforms and subscriber-token links are excluded. Existing startup feeds are sampled up to twenty entries within the same seven-day limit, prioritising unused development reports before commentary; publication thresholds are unchanged.
