# AI Inbox Triage

Reads incoming customer messages (CSV export from a contact form, helpdesk or
mailbox) and uses Claude to label each one:

| Field | Values |
|---|---|
| category | billing, technical_support, sales_lead, complaint, spam, other |
| priority | urgent, high, normal, low |
| sentiment | positive, neutral, negative |
| summary | one sentence |
| suggested_reply | a polite draft in the customer's language |

Results go to a CSV (easy to import into Google Sheets or a CRM). Urgent messages
trigger an instant Telegram alert.

The model's answer is validated against a Pydantic schema (structured output),
so every row has valid, predictable fields.

## Run

```bash
pip install -r requirements.txt
python triage.py sample/messages.csv --offline   # keyword rules, no API key needed
export ANTHROPIC_API_KEY=...                     # or: ant auth login
python triage.py sample/messages.csv             # AI classification
export TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=...
python triage.py sample/messages.csv --notify    # + Telegram alerts for urgent messages
```

Output: `output/triaged.csv`. One failed message never stops the batch; it is
written with an `error` column for a human to check.

## Ideas for real clients

- Pull messages straight from Gmail/IMAP, Zendesk or a webhook instead of CSV
- Write to Google Sheets, Notion, HubSpot or Slack
- Run every 5 minutes as a cron job or an n8n/Make workflow step

## Tests

```bash
python -m pytest -q tests
```

The API call is mocked in tests, so they run offline and free.
