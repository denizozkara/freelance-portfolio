from pathlib import Path
from types import SimpleNamespace

import bot

DOCS = Path(__file__).parent.parent / "docs"


def test_chunks_split_on_headings():
    chunks = bot.load_chunks(DOCS)
    headings = {c.heading for c in chunks}
    assert {"Return policy", "Shipping costs", "Ceramic mugs"} <= headings
    assert all(c.text for c in chunks)


def test_search_finds_relevant_section():
    index = bot.BM25(bot.load_chunks(DOCS))
    top = index.search("how much does shipping cost?")[0][1]
    assert top.heading == "Shipping costs"
    top = index.search("can I put the mug in the dishwasher")[0][1]
    assert top.heading == "Ceramic mugs"
    assert index.search("quantum chromodynamics") == []


class FakeClient:
    def __init__(self):
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text="Free over 750 TL. Source: shipping.md")],
        )


def test_answer_sends_passages_to_claude():
    client = FakeClient()
    answerer = bot.Answerer(DOCS, "claude-opus-5-5", client=client)
    assert answerer.answer("shipping cost?").endswith("shipping.md")
    prompt = client.calls[0]["messages"][0]["content"]
    assert 'source="shipping.md"' in prompt and "750 TL" in prompt


def test_no_hits_skips_api_call():
    client = FakeClient()
    answerer = bot.Answerer(DOCS, "claude-opus-5-5", client=client)
    assert "couldn't find" in answerer.answer("quantum chromodynamics")
    assert client.calls == []
