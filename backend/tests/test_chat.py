import json
from types import SimpleNamespace as NS

import pytest

import app.llm.chat as chat
from app.models import Destination


def dest(id, name, **kw):
    base = dict(region="", country="X", climate="mild", dest_type="city", est_cost=900,
                travel_time_hours=8, activities=["food"], description="", image_url=None)
    return Destination(id=id, name=name, **{**base, **kw})


DESTS = [
    dest(1, "Lima", climate="mild", est_cost=288, activities=["beach", "food", "adventure"]),
    dest(2, "Cancun", climate="tropical", est_cost=453, travel_time_hours=4.2, activities=["beach"]),
    dest(3, "Bali", climate="tropical", est_cost=900, activities=["beach", "wellness"]),
    dest(4, "Prague", climate="temperate", est_cost=600, activities=["history", "nightlife"]),
]


@pytest.fixture
def fake_llm(monkeypatch):
    calls = {"replies": [], "inputs": []}

    async def complete(system, user, max_tokens=1500, **_):
        calls["inputs"].append(json.loads(user))
        return json.dumps(calls["replies"].pop(0))

    monkeypatch.setattr(chat, "complete", complete)
    return calls


def ask(message, history=(), open_id=None, selected_id=None):
    import asyncio
    return asyncio.run(chat.answer(message, list(history), DESTS, lambda _id: [], None, 3,
                                   open_id=open_id, selected_id=selected_id))


@pytest.mark.parametrize("text,expected", [
    ("Which destinations have beaches under $700?", {"activity_types": ["beach"], "max_cost_usd": 700.0}),
    ("no more than 10 hours away with museums", {"activity_types": ["culture"], "max_travel_hours": 10.0}),
    ("somewhere warm", {"climate": ["tropical", "warm"]}),
    ("under $1,200 and within 9.5 hours", {"max_cost_usd": 1200.0, "max_travel_hours": 9.5}),
    ("What can we do in the morning?", {}),
])
def test_search_filter(text, expected):
    assert chat.search_filter(text) == expected


def test_apply_filter():
    f = {"activity_types": ["beach"], "max_cost_usd": 700.0}
    assert [d.name for d in chat.apply_filter(DESTS, f, None)] == ["Lima", "Cancun"]


def test_focus_order():
    assert chat.pick_focus("Tell me about Bali", [], DESTS, open_id=1)[1] == "destinations_asked_about"
    assert chat.pick_focus("What is there to eat?", [], DESTS, open_id=1)[0][0].name == "Lima"
    hist = [{"role": "assistant", "text": "Try Cancun or Bali."}]
    focus, why = chat.pick_focus("Which one is cheaper?", hist, DESTS)
    assert why == "destinations_discussed_earlier" and [d.name for d in focus] == ["Cancun", "Bali"]
    assert chat.pick_focus("Hi there", [], DESTS, selected_id=4)[1] == "group_chosen_destination"


def test_search_answer_is_checked_against_matches(fake_llm):
    fake_llm["replies"] = [
        {"answer": "Lima, Cancun and Bali all have beaches under $700.", "found": True},
        {"answer": "Lima and Cancun have beaches under $700.", "found": True},
    ]
    out = ask("Which destinations have beaches under $700?", selected_id=4)
    assert out["source"] == "llm" and out["answer"].startswith("Lima and Cancun")
    facts = fake_llm["inputs"][0]["facts"]
    assert [d["name"] for d in facts["search"]["matching_destinations"]] == ["Lima", "Cancun"]
    assert "group_chosen_destination" not in facts


def test_invented_numbers_fall_back(fake_llm):
    fake_llm["replies"] = [{"answer": "Lima costs $5 per person.", "found": True}] * 2
    out = ask("How much is Lima?")
    assert out["source"] == "none" and out["answer"] == chat.NO_ANSWER
    assert "number not in data: 5" in out["errors"]


def test_saying_nothing_found_when_search_matched_is_rejected(fake_llm):
    fake_llm["replies"] = [{"answer": "I don't have that information in the trip data.", "found": False}] * 2
    out = ask("Which destinations have beaches?")
    assert out["source"] == "none"


@pytest.mark.parametrize("text,bad", [
    ("You can focus on ‑ ………………………,", True),
    ("I'm sorry, but I have not mat…", True),
    ("Open 08:30–17:00, costs $22.", False),
    ("Lisbon offers museums and food markets.", False),
])
def test_garbled(text, bad):
    assert chat.garbled(text) is bad


def test_chat_endpoint(client, monkeypatch):
    async def complete(system, user, max_tokens=1500, **_):
        assert "Barcelona" in user
        return json.dumps({"answer": "Barcelona has a Beach day you can enjoy.", "found": True})

    monkeypatch.setattr(chat, "complete", complete)
    trip = client.post("/trips", json={"name": "Chat", "days": 3}).json()["id"]
    r = client.post(f"/llm/trips/{trip}/chat", json={"message": "What can we do in Barcelona?"})
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "llm" and r.json()["destinations"] == ["Barcelona"]
    assert client.post(f"/llm/trips/{trip}/chat", json={"message": "x"}).status_code == 422


def test_score_questions_explain_why_when_group_view_is_off():
    import asyncio
    for why in ["Scores stay private until everyone has reviewed the destination cards.",
                "This version of the app does not show how each person's preferences compare."]:
        out = asyncio.run(chat.answer("Why does Ben score low?", [], DESTS, lambda _id: [], None, 3,
                                      group={"available": False, "why": why}))
        assert out["source"] == "notice" and out["answer"] == why


def test_destination_questions_still_work_when_group_view_is_off(fake_llm):
    fake_llm["replies"] = [{"answer": "Lima has a beach and food.", "found": True}]
    out = ask("What can we do in Lima?")
    assert out["source"] == "llm"
    assert fake_llm["inputs"][0]["facts"]["group_scores"]["available"] is False


@pytest.mark.parametrize("text,expected", [
    ("Ben scores low because his travel limit is 6 h and he dislikes nightlife.",
     "Ben scores low because Ben's travel limit is 6 h and Ben dislikes nightlife."),
    ("Cy wants nature. Nothing suits her.", "Cy wants nature. Nothing suits Cy."),
    ("Ada likes it; Ben does not, as it breaks his limit.", "Ada likes it; Ben does not, as it breaks Ben's limit."),
    ("He is unhappy.", "He is unhappy."),
])
def test_neutral_pronouns(text, expected):
    assert chat.neutral_pronouns(text, ["Ada", "Ben", "Cy"]) == expected


def test_hours_must_belong_to_the_person_named():
    facts = {"group_view_of_destinations_asked_about": {"Bangkok": {"members": [
        {"member": "Ben", "their_estimated_travel_hours": 16.1},
        {"member": "Ada", "their_estimated_travel_hours": 17.9}]}}}
    assert chat.person_unit_errors("Ben faces an 18-hour trip.", facts)
    assert not chat.person_unit_errors("Ben faces about 16 hours. Ada travels 18 hours.", facts)


def test_group_chat_ranks_within_the_shortlist(client, monkeypatch):
    from tests.test_destination_review import feedback, setup_trip
    trip, members = setup_trip(client, count=2)
    seen = {}

    async def complete(system, user, max_tokens=1500, **_):
        seen["facts"] = json.loads(user)["facts"]
        return json.dumps({"answer": "Parand and Kai both like Barcelona.", "found": True})

    monkeypatch.setattr(chat, "complete", complete)
    body = {"message": "Who is least happy with the top pick?", "conflict_aware": True}
    first = client.post(f"/llm/trips/{trip}/chat", json=body).json()
    assert first["source"] == "notice" and "private" in first["answer"]

    client.post(f"/trips/{trip}/review/start")
    for m in members:
        feedback(client, trip, m)
    out = client.post(f"/llm/trips/{trip}/chat", json=body).json()
    assert out["source"] == "llm", out["errors"]
    top = seen["facts"]["group_overview"]["top_destinations"]
    assert [r["destination"] for r in top] == ["Barcelona"]
    assert set(top[0]["member_scores"]) == {"Parand", "Kai"}

    plain = client.post(f"/llm/trips/{trip}/chat", json={**body, "conflict_aware": False}).json()
    assert plain["source"] == "notice" and "does not show" in plain["answer"]
