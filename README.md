# cronlens

A cron-expression engine and persistent job scheduler, built and tested as the system under test for
the Software Testing (2026-7) coursework portfolio.

* **Engine** – parse 5-field cron expressions and compute next run times in any time zone.
* **Job store + scheduler** – named jobs in SQLite, fired exactly once each, surviving restarts.
* **Interfaces** – `cronlens` command-line tool and a JSON HTTP API.

See `docs/` for the testing work (one document per learning outcome).
