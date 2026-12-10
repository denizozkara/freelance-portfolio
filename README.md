# Python Automation, Web Scraping & AI Integration — Portfolio

Small, production-style projects that show how I solve common business problems:
collecting data from websites, automating repetitive work, and adding AI to
existing workflows. Each project has its own README, tests and a one-command run.

| Project | What it does | Stack |
|---|---|---|
| [price-tracker](price-tracker/) | Crawls an e-commerce catalogue, saves dated CSV/JSON snapshots, reports price changes, optional Google Sheets sync | requests, BeautifulSoup, gspread |
| [ai-inbox-automation](ai-inbox-automation/) | Classifies incoming customer messages with AI (category, priority, sentiment, reply draft) and sends Telegram alerts for urgent ones | Claude API, Pydantic structured output, Telegram Bot API |
| [docs-qa-telegram-bot](docs-qa-telegram-bot/) | Telegram support bot that answers questions from your own FAQ/policy documents and cites its sources | Claude API, BM25 retrieval, Telegram Bot API |

## How I work

- **Clear scope first:** sites, fields, output format, schedule and number of revisions agreed in writing.
- **Robust by default:** retries with backoff, polite request delays, logging, and graceful handling of bad data.
- **Tested:** every project ships with automated tests (run on every push with GitHub Actions).
- **Easy hand-off:** `requirements.txt`, README with setup steps, and configuration through environment variables.

## Typical jobs I take

- Web scraping: product prices, listings, directories, public datasets → CSV, Excel, Google Sheets, database
- Automation scripts: API integrations, report generation, file processing, scheduled jobs
- AI integrations: classification, extraction, summarisation, chatbots on your own documents
- Bots: Telegram / Discord bots, notifications and alerts

> I only scrape publicly available data and respect each site's terms and rate limits.
