"""AI inbox triage.

Reads incoming customer messages (CSV export from a form, helpdesk or mailbox),
asks Claude to classify each one (category, priority, sentiment, short summary,
suggested reply), writes the results to a CSV and sends a Telegram alert for
urgent messages.

Usage:
    python triage.py sample/messages.csv                 # Claude classification
    python triage.py sample/messages.csv --offline       # keyword rules, no API key
    python triage.py sample/messages.csv --notify        # + Telegram alerts

Environment:
    ANTHROPIC_API_KEY (or `ant auth login`), TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    CLAUDE_MODEL (optional, default claude-opus-5-5)
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
from pathlib import Path
from typing import Literal

import requests
from pydantic import BaseModel

log = logging.getLogger("triage")

Category = Literal["billing", "technical_support", "sales_lead", "complaint", "spam", "other"]
Priority = Literal["urgent", "high", "normal", "low"]


class Triage(BaseModel):
    category: Category
    priority: Priority
    sentiment: Literal["positive", "neutral", "negative"]
    summary: str
    suggested_reply: str


SYSTEM_PROMPT = """You triage inbound customer messages for a small online business.
For each message decide the category, the priority and the sentiment, write a one-sentence
summary, and draft a short, polite reply in the same language as the message.
Priority guide: urgent = money lost, service down or legal threat; high = paying customer
blocked or hot sales lead; normal = routine question; low = spam or no action needed."""


# ---------------------------------------------------------------- classifiers
def classify_with_claude(client, model: str, subject: str, body: str) -> Triage:
    response = client.messages.parse(
        model=model,
        max_tokens=4000,
        output_config={"effort": "low"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Subject: {subject}\n\n{body}"}],
        output_format=Triage,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise ValueError(f"Model returned no result (stop_reason={response.stop_reason})")
    return response.parsed_output


KEYWORDS: list[tuple[str, Category, Priority]] = [
    # first match wins, so the most urgent rules come first
    ("charged twice", "billing", "urgent"),
    ("refund", "billing", "high"),
    ("invoice", "billing", "normal"),
    ("down", "technical_support", "urgent"),
    ("error", "technical_support", "high"),
    ("not working", "technical_support", "high"),
    ("pricing", "sales_lead", "high"),
    ("quote", "sales_lead", "high"),
    ("lawyer", "complaint", "urgent"),
    ("disappointed", "complaint", "high"),
    ("crypto", "spam", "low"),
    ("winner", "spam", "low"),
]


def classify_offline(subject: str, body: str) -> Triage:
    """Rule-based fallback so the pipeline can be demoed without an API key."""
    text = f"{subject} {body}".lower()
    for word, category, priority in KEYWORDS:
        if word in text:
            break
    else:
        category, priority = "other", "normal"
    negative = any(w in text for w in ("angry", "disappointed", "unacceptable", "lawyer", "twice"))
    return Triage(
        category=category,
        priority=priority,
        sentiment="negative" if negative else "neutral",
        summary=(subject or body)[:120],
        suggested_reply="Thanks for reaching out. We have received your message and will get back to you shortly.",
    )


# ---------------------------------------------------------------- notify
def send_telegram(token: str, chat_id: str, text: str) -> None:
    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=15,
    )
    resp.raise_for_status()


def format_alert(row: dict, result: Triage) -> str:
    return (
        f"🚨 {result.priority.upper()} | {result.category}\n"
        f"From: {row.get('from', '?')}\n"
        f"Subject: {row.get('subject', '')}\n"
        f"Summary: {result.summary}"
    )


# ---------------------------------------------------------------- pipeline
def run(
    input_csv: Path,
    output_csv: Path,
    offline: bool,
    notify: bool,
    model: str,
) -> list[dict]:
    client = None
    if not offline:
        import anthropic

        client = anthropic.Anthropic()

    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if notify and not (token and chat_id):
        raise SystemExit("--notify needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")

    with input_csv.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    out_rows = []
    for row in rows:
        subject, body = row.get("subject", ""), row.get("body", "")
        try:
            result = (
                classify_offline(subject, body)
                if offline
                else classify_with_claude(client, model, subject, body)
            )
        except Exception as exc:  # keep the batch going; flag the row for a human
            log.error("Could not classify message %s: %s", row.get("id"), exc)
            out_rows.append({**row, "category": "", "priority": "", "error": str(exc)})
            continue
        out_rows.append({**row, **result.model_dump(), "error": ""})
        log.info("%-4s %-8s %-18s %s", row.get("id"), result.priority, result.category, subject)
        if notify and result.priority == "urgent":
            send_telegram(token, chat_id, format_alert(row, result))

    fields = list(dict.fromkeys(k for r in out_rows for k in r))
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out_rows)

    counts: dict[str, int] = {}
    for r in out_rows:
        counts[r.get("priority") or "error"] = counts.get(r.get("priority") or "error", 0) + 1
    log.info("Done: %s -> %s", json.dumps(counts), output_csv)
    return out_rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", type=Path, default=Path("output/triaged.csv"))
    ap.add_argument("--offline", action="store_true", help="use keyword rules instead of Claude")
    ap.add_argument("--notify", action="store_true", help="send Telegram alerts for urgent messages")
    ap.add_argument("--model", default=os.getenv("CLAUDE_MODEL", "claude-opus-5-5"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run(args.input, args.out, args.offline, args.notify, args.model)


if __name__ == "__main__":
    main()
