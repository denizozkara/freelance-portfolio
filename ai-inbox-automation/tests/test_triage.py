import csv
from types import SimpleNamespace

import triage

SAMPLE = triage.Path(__file__).parent.parent / "sample" / "messages.csv"


def test_offline_rules():
    r = triage.classify_offline("Site is down", "checkout not loading")
    assert (r.category, r.priority) == ("technical_support", "urgent")
    assert triage.classify_offline("hello", "just saying hi").category == "other"


def test_offline_pipeline_writes_csv(tmp_path):
    out = tmp_path / "out.csv"
    rows = triage.run(SAMPLE, out, offline=True, notify=False, model="unused")
    assert len(rows) == 6
    with out.open(encoding="utf-8") as fh:
        written = list(csv.DictReader(fh))
    by_id = {r["id"]: r for r in written}
    assert by_id["1"]["priority"] == "urgent"
    assert by_id["2"]["category"] == "sales_lead"
    assert by_id["4"]["category"] == "spam"


def test_claude_path_uses_structured_output():
    expected = triage.Triage(
        category="billing", priority="urgent", sentiment="negative",
        summary="Double charge", suggested_reply="Sorry, refunding now.",
    )
    calls = {}

    def fake_parse(**kwargs):
        calls.update(kwargs)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=expected)

    client = SimpleNamespace(messages=SimpleNamespace(parse=fake_parse))
    result = triage.classify_with_claude(client, "claude-opus-5-5", "Charged twice", "refund pls")
    assert result == expected
    assert calls["output_format"] is triage.Triage
    assert calls["model"] == "claude-opus-5-5"


def test_alert_format():
    r = triage.classify_offline("Site is down", "")
    text = triage.format_alert({"from": "a@b.c", "subject": "Site is down"}, r)
    assert "URGENT" in text and "a@b.c" in text
