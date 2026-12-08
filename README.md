# AI Automation Workflows

Production-style automations built with **n8n, Python and LLM APIs** for sales and marketing teams.
Each case comes with an importable `workflow.json`, setup notes, test payloads and a short demo.

**Author:** Vlad, AI Automation Specialist. Background: 2 years as a media buyer (Facebook / Google Ads), so every automation here is designed around **CPL, speed-to-lead and conversion**, not just "nodes connected".

## How I build: AI-assisted development

I work with **[Claude Code](https://claude.com/claude-code)** ("vibe coding"). The AI writes first drafts of code, prompts and workflow JSON. I own everything that decides whether the automation works for the business:

- **Design:** the business logic, the data flow and what happens when an external service fails.
- **Review:** I read every change and check every external API call by hand before it goes into a workflow.
- **Testing:** every case has test payloads and a table of expected vs. actual results. Bugs found in testing are fixed and written down (for example the duplicate-lead race condition in case [04](04-crm-ai-lead-router)).
- **Security:** secrets never reach the repo; every export goes through the [sanitizer](scripts/sanitize_workflow.py).

This is how a working, tested automation ships in days instead of weeks.

## Cases

| # | Case | Stack | Status |
|---|---|---|---|
| 00 | [Global Error Handler](00-global-error-handler) | n8n Error Trigger, Telegram | ✅ |
| 01 | [Lead AI Qualifier & Router](01-ai-lead-qualifier) | n8n, Google Gemini, JSON Schema structured output, Google Sheets, Telegram | ✅ |
| 02 | [RAG Telegram Assistant](02-rag-telegram-assistant) | n8n AI Agent, Google Gemini, Postgres + pgvector, Telegram | ✅ |
| 03 | [Ads AI Analyst](03-ads-ai-analyst) | Python, aiogram, Google Sheets, Google Gemini, Meta Marketing API | ✅ |
| 04 | [AI CRM Lead Router](04-crm-ai-lead-router) | n8n, Google Gemini, Uspacy CRM REST API, Telegram, HTML form | ✅ |

## Infrastructure

- Self-hosted **n8n + PostgreSQL** on Railway (`WEBHOOK_URL` and `N8N_ENCRYPTION_KEY` pinned)
- A global error workflow linked to every production workflow, with retries on every external call
- Cloudflare (DNS, Pages/Workers) for landing pages and webhook endpoints

## Repo conventions

- `workflow.json` files are **sanitized**: no credential IDs, chat IDs, spreadsheet IDs or pinned data.
  Run [`scripts/sanitize_workflow.py`](scripts/sanitize_workflow.py) on every new export:

  ```bash
  python scripts/sanitize_workflow.py raw-exports/lead.raw.json 01-ai-lead-qualifier/workflow.json
  ```

  The script exits with an error and writes nothing if it still finds something that looks like a token, a key or a chat ID.
- Placeholders look like `REPLACE_WITH_…`. Replace them after import.
- Raw exports (`*.raw.json`, `raw-exports/`) are git-ignored.
