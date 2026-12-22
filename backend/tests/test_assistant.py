"""The AI layer, tested with a fake provider. No test contacts a real one."""
import json

import anthropic
import httpx2
import pytest

from app import assistant
from app.assistant import Draft, Item, check, numbers, supported

FACTS = [
    {"id": "F1", "kind": "score", "text": "Overall risk score: 50.7 out of 100. It rose by 12.7 points.", "source": "x", "date": None, "url": None},
    {"id": "F2", "kind": "indicator", "text": "Inflation: -4.6 (% y/y).", "source": "BIS", "date": "2026-10-31", "url": None},
    {"id": "F3", "kind": "news", "text": 'Headline: "Central bank holds rates"', "source": "example.org", "date": "2026-12-20", "url": None},
]


def draft(**sections):
    empty = {k: [] for k in assistant.SECTIONS}
    return Draft(**empty | {k: [Item(text=t, facts=f) for t, f in v] for k, v in sections.items()})


def test_numbers_are_read_without_signs_and_days():
    assert numbers("Fell -4.6% by 31 October 2026, or October 31, 2026, from 1,250") == ["4.6", "2026", "2026", "1250"]
    assert numbers("dated 2026-10-31") == ["2026"]


@pytest.mark.parametrize("n, ok", [("50.7", True), ("51", True), ("50", False), ("12.7", True), ("12.8", False), ("13", True)])
def test_rounding_is_allowed_but_new_numbers_are_not(n, ok):
    assert supported(n, ["50.7", "12.7"]) is ok


def test_years_must_match_exactly():
    assert supported("2026", ["2026"]) and not supported("2025", ["2026"])


def test_only_supported_sentences_survive():
    d = draft(summary=[("The score is 50.7.", ["F1"]), ("The score is 62.", ["F1"]), ("Risk is high.", []),
                       ("Risk is high.", ["F9"]), ("Inflation was 4.6% in October 2026.", ["F2"]),
                       ("Inflation was 4.6%.", ["F1"])],
              developments=[("The central bank reportedly held rates.", ["F3"]), ("Inflation eased.", ["F2"])],
              implications=[("Investors could buy the currency.", ["F1"])])
    sections, removed = check(d, FACTS)
    assert [[i["text"] for i in s["items"]] for s in sections] == [
        ["The score is 50.7.", "Inflation was 4.6% in October 2026."], ["The central bank reportedly held rates."]]
    assert len(removed) == 6


def client(reply=None, status=200, stop="end_turn", seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        if status != 200:
            return httpx2.Response(status, json={"type": "error", "error": {"type": "x", "message": "no"}})
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "served-model", "stop_reason": stop,
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
            "content": [{"type": "text", "text": reply}] if reply else []})
    return anthropic.Anthropic(api_key="test", base_url="http://ai.test", max_retries=0, http_client=anthropic.DefaultHttpxClient(
        transport=httpx2.MockTransport(handler)))


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("AI_MODEL", raising=False)


def test_a_briefing_is_written_once_and_then_reused():
    seen = []
    c = client(draft(summary=[("The score is 50.7.", ["F1"])]).model_dump_json(), seen=seen)
    first = assistant.write("Testland", FACTS, c)
    assert first["model"] == "served-model" and first["sections"][0]["items"][0]["facts"] == ["F1"]
    assert assistant.write("Testland", FACTS, c) == first == assistant.saved("Testland", FACTS)
    assert len(seen) == 1
    assert assistant.saved("Testland", FACTS[:1]) is None   # different facts, different briefing
    assert "F2" in seen[0]["messages"][0]["content"] and seen[0]["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.parametrize("kwargs, message", [
    ({"status": 401}, "credentials"), ({"status": 429}, "rate limiting"), ({"status": 500}, "error"),
    ({"status": 404}, "AI_MODEL"), ({"reply": '{"summary": ['}, "malformed"), ({"stop": "refusal"}, "declined"),
    ({"stop": "schema_enforcement_failed"}, "not usable"),
    ({"reply": draft(summary=[("It is 99.9.", ["F1"])]).model_dump_json()}, "failed every source check"),
])
def test_failures_are_explained_and_never_stored(kwargs, message):
    with pytest.raises(assistant.AssistantError, match=message):
        assistant.write("Testland", FACTS, client(**kwargs))
    assert assistant.saved("Testland", FACTS) is None


def test_works_without_credentials(monkeypatch):
    monkeypatch.setattr(assistant, "make_client", lambda: None)
    with pytest.raises(assistant.AssistantError, match="not set up"):
        assistant.write("Testland", FACTS)
