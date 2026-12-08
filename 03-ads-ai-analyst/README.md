# 03 · Ads AI Analyst (Python + LLM)

> A Telegram bot that sends a daily Facebook Ads report: spend, leads, CPL, problem campaigns and what to do about them.

<img src="screenshots/report.png" width="420" alt="Daily report in Telegram">

All data in the screenshot and in `demo/` is fictional.

_Built with AI-assisted development ([Claude Code](https://claude.com/claude-code)): the AI drafted the Python code, I reviewed it, ran the tests and checked the numbers against an Ads Manager export._

## Business problem

A business owner sees hundreds of numbers in Ads Manager but not the answer to "is it getting worse, and what do I do today?". By the time somebody notices that a campaign spends without leads, the budget is gone.

## How it works

```mermaid
flowchart LR
  F[Facebook Ads] -->|connector, daily| S[(Google Sheet)]
  S -->|09:00 Kyiv| M[Python: metrics and alerts]
  C[Ads Manager CSV<br/>sent to the bot] --> M
  A[Meta Marketing API] -.-> M
  M --> L[Gemini: explanation and next steps]
  L --> G{Every number<br/>exists in the report?}
  G -->|yes| T[Telegram]
  G -->|no, twice| N[Report without AI] --> T
```

Input data (fictional):

![Google Sheet with daily campaign statistics](screenshots/sheet.png)

- **Python calculates, the LLM explains.** The model never does the math.
- **Number check.** If the answer contains a number that is not in the report, the request is repeated. After a second failure the client gets the report without the AI part.
- **Media buyer logic.** A campaign is judged only after it has spent twice the average CPL, so two unlucky clicks do not trigger an alert.
- **Retries.** If Gemini is overloaded, the request is repeated for about a minute. If it still fails, the client gets the numbers without the AI part.
- **It does not fail silently.** If the sheet is unavailable or the data is old, the owner gets a message with the reason.

| File | Job |
|---|---|
| `sheet.py`, `ads_csv.py`, `meta_api.py` | Three data sources, one row format |
| `metrics.py` | CPL, period comparison, alerts |
| `analyst.py` | Gemini request and number check |
| `telegram_text.py`, `main.py` | Message text, bot commands, daily schedule |

## What has been tested

- Spend, leads, CPL, impressions and link clicks for 30 days match Ads Manager on a real export (not published).
- The full chain (Google Sheet, metrics, Gemini, Telegram) works.
- The Meta Marketing API module is tested on mocked responses only, not on a live ad account.

```bash
python -m unittest tests/test_bot.py
```

## Setup

1. Copy `.env.example` to `.env` and fill it in.
2. Import `demo/demo_sheet.csv` into a new Google Sheet and share it with your service account as a viewer. For real data, let a connector fill the same columns.
3. Run the bot:

   ```bash
   pip install -r requirements.txt
   python main.py
   ```

Commands: `/report` (owner only), `/demo`, or send a CSV export from Ads Manager.

On Railway, set the root directory to `03-ads-ai-analyst` and put the text of the service account key in `GOOGLE_KEY`.
