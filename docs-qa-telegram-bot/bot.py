"""Docs Q&A Telegram bot.

Answers customer questions from a folder of business documents (FAQ, policies,
product sheets as .md/.txt). Relevant passages are found with a lightweight
BM25 search, then Claude writes a short answer grounded in those passages and
names its sources. If the documents don't cover the question, the bot says so
instead of guessing.

Usage:
    python bot.py --ask "What is your return policy?"   # one question, CLI
    python bot.py                                        # run the Telegram bot

Environment:
    ANTHROPIC_API_KEY (or `ant auth login`), TELEGRAM_BOT_TOKEN
    DOCS_DIR (default ./docs), CLAUDE_MODEL (default claude-opus-5-5)
"""
from __future__ import annotations

import argparse
import logging
import math
import os
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import requests

log = logging.getLogger("bot")
TOKEN_RE = re.compile(r"[a-zA-Z0-9çğıöşüÇĞİÖŞÜ]+")
STOPWORDS = set("a an the is are was were of to in on for and or with what how do does can i you your we our it this that".split())


@dataclass
class Chunk:
    source: str
    heading: str
    text: str


# ---------------------------------------------------------------- retrieval
def tokenize(text: str) -> list[str]:
    return [t for t in (m.lower() for m in TOKEN_RE.findall(text)) if t not in STOPWORDS]


def load_chunks(docs_dir: Path) -> list[Chunk]:
    """Split each document into sections at markdown headings."""
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.rglob("*")):
        if path.suffix.lower() not in {".md", ".txt"}:
            continue
        heading, buf = path.stem, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                if "".join(buf).strip():
                    chunks.append(Chunk(path.name, heading, "\n".join(buf).strip()))
                heading, buf = line.lstrip("# ").strip(), []
            else:
                buf.append(line)
        if "".join(buf).strip():
            chunks.append(Chunk(path.name, heading, "\n".join(buf).strip()))
    return chunks


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.docs = [tokenize(f"{c.heading} {c.heading} {c.text}") for c in chunks]
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def search(self, query: str, k: int = 4) -> list[tuple[float, Chunk]]:
        q = tokenize(query)
        scored = []
        for doc, chunk in zip(self.docs, self.chunks):
            tf = Counter(doc)
            score = sum(
                self.idf.get(t, 0) * tf[t] * (self.k1 + 1)
                / (tf[t] + self.k1 * (1 - self.b + self.b * len(doc) / self.avgdl))
                for t in q
            )
            if score > 0:
                scored.append((score, chunk))
        return sorted(scored, key=lambda s: s[0], reverse=True)[:k]


# ---------------------------------------------------------------- answering
SYSTEM_PROMPT = """You are the customer support assistant of a small online shop.
Answer only from the passages provided. Keep answers under 80 words and reply in the
customer's language. End with "Source: <file names>". If the passages do not contain
the answer, say you don't know and that a team member will follow up; do not guess."""


def build_prompt(question: str, hits: list[tuple[float, Chunk]]) -> str:
    passages = "\n\n".join(
        f'<passage source="{c.source}" section="{c.heading}">\n{c.text}\n</passage>' for _, c in hits
    ) or "(no relevant passages found)"
    return f"{passages}\n\nCustomer question: {question}"


class Answerer:
    def __init__(self, docs_dir: Path, model: str, client=None):
        self.index = BM25(load_chunks(docs_dir))
        self.model = model
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        log.info("Indexed %d sections from %s", len(self.index.chunks), docs_dir)

    def answer(self, question: str) -> str:
        hits = self.index.search(question)
        if not hits:
            return "I couldn't find that in our documents. A team member will get back to you."
        response = self.client.messages.create(
            model=self.model,
            max_tokens=4000,
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_prompt(question, hits)}],
        )
        if response.stop_reason == "refusal":
            return "Sorry, I can't help with that. A team member will follow up."
        return "".join(b.text for b in response.content if b.type == "text").strip()


# ---------------------------------------------------------------- telegram
def run_telegram(answerer: Answerer, token: str) -> None:
    api = f"https://api.telegram.org/bot{token}"
    offset = 0
    log.info("Bot started, waiting for messages")
    while True:
        try:
            resp = requests.get(f"{api}/getUpdates", params={"timeout": 50, "offset": offset}, timeout=60)
            resp.raise_for_status()
            for update in resp.json().get("result", []):
                offset = update["update_id"] + 1
                msg = update.get("message") or {}
                text, chat_id = msg.get("text"), msg.get("chat", {}).get("id")
                if not text or chat_id is None:
                    continue
                if text.startswith("/start"):
                    reply = "Hi! Ask me anything about our shipping, returns or products."
                else:
                    reply = answerer.answer(text)
                requests.post(f"{api}/sendMessage", json={"chat_id": chat_id, "text": reply}, timeout=15)
        except Exception as exc:  # network hiccups must not kill the bot
            log.warning("Polling error: %s; retrying in 5s", exc)
            time.sleep(5)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ask", help="answer one question and exit")
    ap.add_argument("--docs", type=Path, default=Path(os.getenv("DOCS_DIR", Path(__file__).parent / "docs")))
    ap.add_argument("--model", default=os.getenv("CLAUDE_MODEL", "claude-opus-5-5"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    answerer = Answerer(args.docs, args.model)
    if args.ask:
        print(answerer.answer(args.ask))
        return
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN (from @BotFather) or use --ask")
    run_telegram(answerer, token)


if __name__ == "__main__":
    main()
