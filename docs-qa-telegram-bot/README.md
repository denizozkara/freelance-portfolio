# Docs Q&A Telegram Bot

A customer-support bot that answers questions **only from your own documents**
(FAQ, shipping and return policies, product sheets) and names its sources. If the
documents don't cover a question, it says so and hands over to a human instead of
making things up.

## How it works

1. `docs/` is split into sections at markdown headings.
2. A BM25 search finds the most relevant sections for each question (no vector DB needed).
3. Claude writes a short answer from those sections only, in the customer's language.
4. Questions with no relevant section are answered without an API call.

## Run

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...          # or: ant auth login
python bot.py --ask "How long does a refund take?"

export TELEGRAM_BOT_TOKEN=...         # create a bot with @BotFather
python bot.py                         # starts the Telegram bot (long polling)
```

Put your own `.md` or `.txt` files in `docs/` (or point `DOCS_DIR` elsewhere).

## Tests

```bash
python -m pytest -q tests
```
