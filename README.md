# Vaminjast monitor diagnostics

Automatic production monitoring was migrated to HetrixTools on 2026-12-12 after GitHub scheduled runs could not be verified. The external service checks the public website every minute from four locations and sends outage/recovery alerts using its native Telegram integration.

This repository retains manual diagnostics only. Its workflow has no schedule and must not be described as the active production watchdog.

Read-only public health monitoring for https://www.vaminjast.com.

Checks the website, mobile web UI, loan catalogue, canonical redirect and authentication contract. The OTP probe uses an invalid phone number and never sends an SMS or creates an account. No SSH key, database access or customer information is used.

GitHub Actions is manual-only. Two consecutive failures trigger a Persian Telegram alert. Two successful checks trigger recovery. Repeated outage notices are limited to once per hour. Deduplication state is held in Actions Cache; losing the cache resets this history.

Required repository Secrets: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Never put their values in files, workflow inputs, commits or logs.

Manual workflow inputs: `test_alert` sends a setup message; `drill` simulates alert and recovery using a separate state directory. It does not interrupt the website. Test messages explicitly identify themselves as simulated.

Run tests: `python3 -m unittest discover -s tests`.
