import json

from app.llm.explain import validate

INP = {
    "destination": "Lima", "group_score": 85, "conflicts": [],
    "members": [
        {"member": "Anthony", "score": 79, "problems": ["climate 'arid' is not in preferred climates"]},
        {"member": "Kai", "score": 96, "problems": ["matches something this member actively dislikes"]},
    ],
}


def _raw(anthony: str, kai: str = "Interested. Score 96.", headline: str = "Anthony fits least.") -> str:
    return json.dumps({"headline": headline, "per_member": [
        {"member": "Anthony", "line": anthony}, {"member": "Kai", "line": kai}]})


def test_unpreferred_climate_is_not_a_dislike():
    out, errs = validate(_raw("Dislikes arid climate. Score 79."), INP, [])
    assert out is None and "invented dislike for Anthony" in errs


def test_does_not_prefer_passes():
    out, errs = validate(_raw("Does not prefer arid climate. Score 79."), INP, [])
    assert out is not None and errs == []


def test_stated_dislike_passes():
    out, errs = validate(_raw("Does not prefer arid climate.", kai="Dislikes something here."), INP, [])
    assert out is not None


def test_dislike_in_headline_without_any_dislike_fails():
    inp = {**INP, "members": INP["members"][:1] + [{"member": "Kai", "score": 96, "problems": []}]}
    _, errs = validate(_raw("Score 79.", headline="Anthony avoids arid places."), inp, [])
    assert "invented dislike in headline" in errs
