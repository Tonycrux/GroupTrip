import json

import pytest

import app.llm.review as review_llm
from tests.test_destination_review import feedback, setup_trip


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    review_llm._cache.clear()
    calls = {"reply": None, "count": 0}

    async def complete(system, user, max_tokens=1500, **_):
        calls["count"] += 1
        inp = json.loads(user)
        return calls["reply"](inp) if calls["reply"] else "not json"

    monkeypatch.setattr(review_llm, "complete", complete)
    return calls


def finished_round(client, comments):
    trip, members = setup_trip(client, count=len(comments))
    client.post(f"/trips/{trip}/review/start")
    for m, c in zip(members, comments):
        assert feedback(client, trip, m, comment=c).status_code == 200
    return trip, members


def test_summary_waits_for_everyone(client):
    trip, members = setup_trip(client)
    client.post(f"/trips/{trip}/review/start")
    feedback(client, trip, members[0], comment="Too pricey")
    assert client.get(f"/llm/trips/{trip}/review/summary").status_code == 409


def test_summary_uses_checked_llm_output(client, fake_llm):
    trip, members = finished_round(client, ["Nothing over 900 please", "Love the climate here"])

    def reply(inp):
        dest = inp["comments"][0]["destination"]
        return json.dumps({
            "headline": "Price matters to Parand; Kai likes the climate.",
            "themes": [],
            "comments": [
                {"member": "Parand", "destination": dest, "reason": "price",
                 "limit": {"type": "budget", "operator": "<=", "value": 900,
                           "status": "flexible", "text": "Nothing over 900"}},
                {"member": "Kai", "destination": dest, "reason": "climate", "limit": None},
            ]})

    fake_llm["reply"] = reply
    body = client.get(f"/llm/trips/{trip}/review/summary").json()
    assert body["source"] == "llm", body["errors"]
    assert body["tallies"][0]["likes"] == 2
    by_member = {c["member"]: c for c in body["comments"]}
    assert by_member["Parand"]["limit"]["value"] == 900
    assert by_member["Parand"]["member_id"] == members[0]["id"]
    assert by_member["Kai"]["limit"] is None


def test_invented_limit_falls_back_to_template(client, fake_llm):
    trip, _ = finished_round(client, ["Looks fun"])

    def reply(inp):
        dest = inp["comments"][0]["destination"]
        return json.dumps({
            "headline": "Parand is in.", "themes": [],
            "comments": [{"member": "Parand", "destination": dest, "reason": "price",
                          "limit": {"type": "budget", "operator": "<=", "value": 500,
                                    "status": "fixed", "text": "max 500"}}]})

    fake_llm["reply"] = reply
    body = client.get(f"/llm/trips/{trip}/review/summary").json()
    assert body["source"] == "template"
    assert "limit not stated by Parand" in body["errors"]
    assert all(c["limit"] is None for c in body["comments"])


def test_no_comments_skips_the_llm(client, fake_llm):
    trip, _ = finished_round(client, ["", ""])
    body = client.get(f"/llm/trips/{trip}/review/summary").json()
    assert fake_llm["count"] == 0
    assert body["source"] == "template" and body["comments"] == []


def test_climate_is_not_read_as_lima():
    inp = {"tallies": [], "comments": [
        {"member": "A", "destination": "Bali", "vote": "like", "comment": "nice"}]}
    raw = json.dumps({"headline": "The climate suits A.", "themes": [],
                      "comments": [{"member": "A", "destination": "Bali", "reason": "climate"}]})
    out, errs = review_llm._validate(raw, inp, ["Lima"])
    assert out is not None, errs


def test_limit_without_a_value_is_dropped():
    inp = {"tallies": [], "comments": [
        {"member": "A", "destination": "Bali", "vote": "dislike", "comment": "Not my kind of climate"}]}
    raw = json.dumps({"headline": "A dislikes Bali.", "themes": [], "comments": [
        {"member": "A", "destination": "Bali", "reason": "climate",
         "limit": {"type": "climate", "operator": "avoid", "value": None,
                   "status": "flexible", "text": "Not my kind of climate"}}]})
    out, errs = review_llm._validate(raw, inp, [])
    assert out is not None, errs
    assert out.comments[0].limit is None


def test_first_json_ignores_fences_and_trailing_junk():
    from app.llm.client import first_json
    assert json.loads(first_json('```json\n{"a": 1}}\n```')) == {"a": 1}
    assert json.loads(first_json('Here you go: {"a": [1, 2]} hope it helps')) == {"a": [1, 2]}
