# Photographs for every news story and startup

Every new daily publication must include a licensed, reachable and unique real photograph for **each** World Today and Startup Radar item. A high total photo count cannot compensate for one missing story image. The same check applies when publishing a validated preview.

The AI supplies a short exact-subject query and a concrete related-context query, checked during the content/source audit. Python first uses exact subject pages and approved source-specific photos, then related technology/institution/sector photographs. A small subject-file index batches known Wikimedia metadata requests to avoid dependence on an overloaded search index; its entries are candidate filenames, not permission to skip license checks. Additional Wikimedia and Openverse searches are bounded and paced. The original source, photographer and license accompany every selected image. Context captions do not claim that a different manufacturer's product, another institution or an older photograph depicts the reported event or the featured company's own facilities.

Images are checked against the recent-image ledger, including different thumbnail sizes of the same file. AI-generated images, illustrations, charts, logos, postcards and historical startup-context substitutes are rejected. Available metadata supports relevance checks; those checks cannot prove image authenticity or perfect semantic relevance.

Openverse queries are capped at 32 per run, use anonymous page sizes no larger than twenty, and are paced. Wikimedia API requests are paced separately. HTTP 429 stops further requests to that provider for the run; no account rotation, proxies, paid API or rate-limit bypass is used. A lookup failure leaves the prior published edition intact and lets the existing Paris-time recovery schedule retry.

The daily schedule remains 07:00 Europe/Paris, with recovery attempts at 07:30, 08:00 and 09:00. This enforces complete coverage on successful new publications; it cannot guarantee provider availability or an exact publication minute.

`test_photos=true` prepares an artifact from the current audited edition with no new prose, AI calls or database writes. `publish_test_run` verifies successful trusted-main provenance, checks every required photo again and publishes that artifact atomically while retaining its prior revision. Previously reviewed images may remain on the same current edition; they cannot be reassigned to another story or reused in a new daily edition during the recent-image window.
