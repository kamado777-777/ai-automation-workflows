# 00 · Global Error Handler (n8n → Telegram)

One active workflow that catches failures from **every** production workflow and sends an alert to a tech chat.

```
Error Trigger → Format Alert (Code, HTML-escaped) → Telegram: Tech Alert (retry ×3)
```

![alert](screenshot-alert.png)

The alert contains:

- workflow name and ID
- the node that failed (`lastNodeExecuted`), or `Trigger` if the trigger itself failed
- error message and description (trimmed to 1,500 characters)
- execution mode, and *retry of #…* when the run was a retry
- a direct link to the execution (needs `WEBHOOK_URL` set on the instance)

## Setup

1. Import `workflow.json`, select your Telegram credential, and replace `REPLACE_WITH_TECH_CHAT_ID`.
2. Save it. You don't need to activate it: n8n calls an error workflow directly whenever a linked workflow fails.
3. In each production workflow, open *Settings → Error workflow* and select **Global Error Handler**.
4. Test it: temporarily break a node (for example, a wrong Sheet ID), then send a production webhook call. Manual runs from the editor **do not** trigger error workflows.
