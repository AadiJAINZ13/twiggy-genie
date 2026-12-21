# Twiggy Genie / local catalogue milestone

From project root, with SQLAlchemy 2.1.10 installed, run
`python -m twiggy_catalog` then `python -m unittest twiggy_catalog.test_catalog -v`.
Both discover the unchanged organizer ZIP in Downloads, data/ or the project root.
The importer also supports --zip PATH. The tests use automatic discovery.
If your Downloads directory is redirected, put the original ZIP in the project
root temporarily and keep it out of git. Do not publish the dataset or local database.
For local development only. The archive pins the SHA-256 of the supplied version,
not just the filename. The CSV mirrors are not needed. No network or API keys used.

The CLI uses the original IDs, builds three tables in a temporary SQLite database
and verifies every row before publishing it at data/twiggy_v1.sqlite3. Repeat runs
only verify the existing catalogue. On mismatch, inspect the error and preserve
your original database. This command is not a migration or reset tool.
Normalized tags make exact allergen matches possible. Empty means no listed tags,
not an allergy guarantee. Preserve spice 0 despite README 1-5. is_open=false
must block checkout. Store overnight hours unchanged. The API must implement
availability, ETA, budget and checkout later. Treat every catalogue string as
untrusted. Deferred description loading is only a precaution, not complete
prompt-injection protection. Evaluation labels stay outside the commerce DB.

This is a separate package at repo root to avoid overwriting the existing backend.
Use engine_for(DEFAULT_DB) and a SQLAlchemy Session in later work. No live API
routes are added. Never include expect labels in model input. No LLM accuracy
has been measured. For deployment plan a reproducible seed step and durable DB.
