import json
import re
from functools import lru_cache

from pydantic import BaseModel, ValidationError

from app.config import settings
from app.engine.travel import estimate_hours
from app.llm.client import complete, first_json
from app.llm.explain import _nums
from app.llm.prompts import SYS_CHAT

MAX_FOCUS = 3
MAX_EARLIER = 8
MAX_HISTORY = 6
NO_ANSWER = "Sorry, I couldn't answer that reliably from the trip data. Try asking about one destination."


class Reply(BaseModel):
    answer: str
    found: bool


@lru_cache(maxsize=1)
def _provenance() -> dict[str, dict]:
    try:
        rows = json.loads((settings.data_dir / "provenance.json").read_text())
    except (OSError, ValueError):
        return {}
    return {r["name"].casefold(): r for r in rows}


def _mentioned(text: str, destinations) -> list:
    return [d for d in destinations
            if re.search(rf"\b{re.escape(d.name)}\b", text, re.IGNORECASE)]


def pick_focus(message: str, history: list[dict], destinations, open_id=None,
               selected_id=None) -> tuple[list, str]:
    """Destinations to give full facts for, and why they were picked."""
    by_id = {d.id: d for d in destinations}
    named = _mentioned(message, destinations)
    if named:
        return named[:MAX_FOCUS], "destinations_asked_about"
    if open_id in by_id:
        return [by_id[open_id]], "destination_being_viewed"
    for turn in reversed(history):
        earlier = _mentioned(turn["text"], destinations)
        if earlier:
            return earlier[:MAX_EARLIER], "destinations_discussed_earlier"
    if selected_id in by_id:
        return [by_id[selected_id]], "group_chosen_destination"
    return [], ""


def _hhmm(t) -> str | None:
    return t.strftime("%H:%M") if t else None


def destination_facts(dest, activities, origin: str | None, trip_days: int) -> dict:
    prov = _provenance().get(dest.name.casefold(), {})
    facts = {
        "name": dest.name, "region": dest.region, "country": dest.country,
        "type": dest.dest_type, "climate": dest.climate,
        "description": dest.description,
        "estimated_cost_per_person_usd": round(dest.est_cost),
        "cost_note": f"for a {trip_days}-day stay, excluding flights",
        "activity_types": dest.activities,
        "activities": [{
            "name": a.name, "type": a.type, "cost_usd": round(a.est_cost),
            "duration_hours": a.duration_hours,
            "opens": _hhmm(a.open_from), "closes": _hhmm(a.open_to),
            "minutes_from_centre": a.travel_time_min, "description": a.description,
        } for a in activities],
    }
    if prov.get("climate_normals"):
        facts["climate_averages_c_mm"] = prov["climate_normals"]
    for key in ("budget_daily_usd", "midrange_daily_usd", "luxury_daily_usd"):
        if prov.get(key) is not None:
            facts[key] = prov[key]
    hours = estimate_hours(origin, dest.name) if origin else None
    if hours is not None:
        facts["estimated_travel_hours_from_your_city"] = hours
    return facts


def catalogue(destinations, origin: str | None = None) -> list[dict]:
    return [{"name": d.name, "country": d.country, "type": d.dest_type, "climate": d.climate,
             "estimated_cost_per_person_usd": round(d.est_cost), "activity_types": d.activities,
             "estimated_travel_hours": _travel(d, origin)}
            for d in destinations]


ACTIVITY_WORDS = {
    "beach": r"beach(?:es)?|seaside|swim(?:ming)?",
    "nightlife": r"nightlife|night ?life|party|parties|bars?|clubs?|clubbing",
    "nature": r"nature|outdoors?|hik(?:e|es|ing)|parks?",
    "adventure": r"adventure|adventurous|extreme",
    "wellness": r"wellness|spas?|relax(?:ing|ation)?",
    "history": r"history|historic(?:al)?",
    "food": r"food|foodie|cuisine|eat(?:ing)?|restaurants?",
    "shopping": r"shopping|shops?|markets?",
    "culture": r"culture|cultural|museums?|art|galler(?:y|ies)",
}
CLIMATE_WORDS = {
    "hot": {"tropical", "warm", "arid"}, "warm": {"warm", "tropical"}, "sunny": {"warm", "tropical", "arid"},
    "tropical": {"tropical"}, "mild": {"mild"}, "temperate": {"temperate"}, "cold": {"cold", "continental"},
    "cool": {"cold", "continental", "temperate"}, "dry": {"arid"}, "arid": {"arid"},
}
TYPE_WORDS = {"island": "island", "islands": "island", "mountain": "mountain", "mountains": "mountain",
              "coastal": "coastal city", "coast": "coastal city"}
_MAX = r"(?:under|below|less than|cheaper than|at most|max(?:imum)?|up to|within|no more than)"


def search_filter(message: str) -> dict:
    text = message.lower()
    f: dict = {}
    acts = [a for a, pat in ACTIVITY_WORDS.items() if re.search(rf"\b(?:{pat})\b", text)]
    if acts:
        f["activity_types"] = acts
    climates = set().union(*[c for w, c in CLIMATE_WORDS.items() if re.search(rf"\b{w}\b", text)])
    if climates:
        f["climate"] = sorted(climates)
    types = {t for w, t in TYPE_WORDS.items() if re.search(rf"\b{w}\b", text)}
    if types:
        f["type"] = sorted(types)
    cost = re.search(rf"{_MAX}\s*(?:usd\s*)?\$?\s*(\d[\d,]*)(?![\d,])(?!\s*(?:h|hr|hrs|hours?)\b)", text)
    if cost:
        f["max_cost_usd"] = float(cost.group(1).replace(",", ""))
    hours = re.search(rf"{_MAX}\s*(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hours?)\b", text)
    if hours:
        f["max_travel_hours"] = float(hours.group(1))
    return f


def _travel(d, origin: str | None) -> float:
    est = estimate_hours(origin, d.name) if origin else None
    return est if est is not None else d.travel_time_hours


def apply_filter(destinations, f: dict, origin: str | None) -> list:
    out = []
    for d in destinations:
        if any(a not in d.activities for a in f.get("activity_types", [])):
            continue
        if f.get("climate") and d.climate not in f["climate"]:
            continue
        if f.get("type") and d.dest_type not in f["type"]:
            continue
        if "max_cost_usd" in f and d.est_cost > f["max_cost_usd"]:
            continue
        if "max_travel_hours" in f and _travel(d, origin) > f["max_travel_hours"]:
            continue
        out.append(d)
    return out


GROUP_WORDS = (r"\b(score[sd]?|scoring|rank(?:ed|ing)?|first|top|low(?:est)?|high(?:est)?|happ(?:y|iest|ier)|unhappy"
               r"|disagree\w*|conflict\w*|clash\w*|split|contested|fair\w*|why|who|everyone|group|veto\w*"
               r"|limit\w*|budget)\b")


SCORE_WORDS = (r"\b(scores?|scored|scoring|rank(?:ed|ing)?|(?:least|most|un)?happ(?:y|iest|ier)|disagree\w*"
               r"|conflict\w*|clash\w*|contested|fair(?:est|ness)?|veto\w*)\b")


def member_view(sm, limits: dict) -> dict:
    view = {"member": sm.member_name, "score": round(sm.score),
            "score_breakdown": sm.breakdown, "fixed_limits_broken": sm.hard_violations,
            "their_stated_preferences": limits.get(sm.member_id, {})}
    if sm.travel_time_hours is not None:
        view["their_estimated_travel_hours"] = sm.travel_time_hours
    return view


def destination_group_view(sd, rank: int, total: int, rule: str, limits: dict, names: dict) -> dict:
    return {"rank": rank, "out_of": total, "group_score": round(sd.group_score), "ranking_rule": rule,
            "vetoed_by": [names.get(i, "someone") for i in sd.vetoed_by],
            "conflicts": [c.summary for c in sd.conflicts],
            "members": [member_view(m, limits) for m in sd.member_scores]}


def group_overview(ranked: list, rule: str, top: int = 10) -> dict:
    def row(sd, rank):
        ms = sorted(sd.member_scores, key=lambda m: m.score)
        return {"rank": rank, "destination": sd.destination.name, "group_score": round(sd.group_score),
                "member_scores": {m.member_name: round(m.score) for m in sd.member_scores},
                "lowest": ms[0].member_name if ms else None,
                "why_lowest_scores_lower": (ms[0].hard_violations + ms[0].reasons)[:3] if ms else [],
                "conflicts": [c.summary for c in sd.conflicts][:3], "vetoed": bool(sd.vetoed_by)}
    rows = [row(sd, i + 1) for i, sd in enumerate(ranked)]
    open_rows = [r for r in rows if not r["vetoed"] and len(r["member_scores"]) > 1]
    contested = sorted(open_rows, key=lambda r: max(r["member_scores"].values()) - min(r["member_scores"].values()),
                       reverse=True)[:5]
    return {"ranking_rule": rule, "top_destinations": rows[:top],
            "most_contested_destinations": [{**r, "score_gap": max(r["member_scores"].values()) - min(r["member_scores"].values())}
                                        for r in contested]}


def garbled(text: str) -> bool:
    letters = sum(c.isalnum() for c in text)
    return (len(text.split()) < 3 or letters < 0.6 * len(text.replace(" ", ""))
            or re.search(r"(\S)\1{4,}", text) is not None
            or text.rstrip().endswith(("…", "...")))


_HOURS_KEY = re.compile(r"hours")
_MONEY_KEY = re.compile(r"usd|cost|budget|price")
_ANS_HOURS = re.compile(r"(\d+(?:\.\d+)?)\s*[-\u2011]?\s*(?:h\b|hrs?\b|hours?\b)", re.IGNORECASE)
_ANS_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:usd|dollars)\b", re.IGNORECASE)


def unit_values(obj, key: str = "", out=None) -> dict[str, set[float]]:
    out = out if out is not None else {"hours": set(), "money": set()}
    if isinstance(obj, dict):
        for k, v in obj.items():
            unit_values(v, k.lower(), out)
    elif isinstance(obj, list):
        for v in obj:
            unit_values(v, key, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if _HOURS_KEY.search(key):
            out["hours"].add(float(obj))
        if _MONEY_KEY.search(key):
            out["money"].add(float(obj))
    elif isinstance(obj, str):
        out["hours"] |= {float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*h\b", obj)}
        out["money"] |= {float(x) for x in re.findall(r"(?:cost|budget)\s+(\d+(?:\.\d+)?)", obj)}
    return out


def unit_errors(answer: str, facts: dict, said_by_user: str) -> list[str]:
    known = unit_values(facts)
    asked = unit_values(said_by_user)
    errs = []
    for m in _ANS_HOURS.finditer(answer):
        n = float(m.group(1))
        if not any(abs(n - k) <= 0.5 for k in known["hours"] | asked["hours"] | set(_nums(said_by_user))):
            errs.append(f"travel/duration hours not in data: {n:g}")
    for m in _ANS_MONEY.finditer(answer):
        n = float((m.group(1) or m.group(2)).replace(",", ""))
        if not any(abs(n - k) <= 1 for k in known["money"] | set(_nums(said_by_user))):
            errs.append(f"price not in data: {n:g}")
    return errs


_GENDERED = re.compile(r"\b(he|she|him|his|her|hers|himself|herself)\b", re.IGNORECASE)
_NOT_A_NOUN = {"and", "or", "but", "to", "in", "on", "at", "for", "with", "from", "by", "as", "than",
               "is", "was", "would", "will", "can", "could", "should", "does", "if", "because", "so", "the", "a"}


def _named(text: str, people: list[str]) -> list[str]:
    return [n for n in people if re.search(rf"\b{re.escape(n)}\b", text)]


def neutral_pronouns(text: str, people: list[str]) -> str:
    """Replace gendered pronouns with the most recently named person, so nobody's gender is assumed."""
    if not people or not _GENDERED.search(text):
        return text
    mentions = sorted((m.start(), n) for n in people for m in re.finditer(rf"\b{re.escape(n)}\b", text))

    def swap(m: re.Match) -> str:
        before = [n for pos, n in mentions if pos < m.start()]
        if not before:
            return m.group(0)
        person, word = before[-1], m.group(1).lower()
        if word in {"he", "she", "him"}:
            return person
        if word in {"his", "hers"}:
            return f"{person}'s"
        if word in {"himself", "herself"}:
            return "themself"
        nxt = re.match(r"\s+([A-Za-z\-]+)", text[m.end():])
        return f"{person}'s" if nxt and nxt.group(1).lower() not in _NOT_A_NOUN else person

    return _GENDERED.sub(swap, text)


def person_unit_errors(answer: str, facts: dict) -> list[str]:
    """Hours in a sentence about one person must be that person's, or an activity's duration."""
    own: dict[str, set[float]] = {}
    for key, views in facts.items():
        if key.startswith("group_view_of_"):
            for view in views.values():
                for m in view["members"]:
                    own.setdefault(m["member"], set()).update(unit_values(m)["hours"])
    if not own:
        return []
    durations = {float(x) for x in re.findall(r'"duration_hours": (\d+(?:\.\d+)?)', json.dumps(facts))}
    errs = []
    for sentence in re.split(r"(?<=[.!?])\s+", answer):
        people = _named(sentence, list(own))
        if len(people) != 1:
            continue
        for m in _ANS_HOURS.finditer(sentence):
            n = float(m.group(1))
            if not any(abs(n - k) <= 0.5 for k in own[people[0]] | durations):
                errs.append(f"hours given for {people[0]} are not {people[0]}'s: {n:g}")
    return errs


def check(reply: Reply, facts: dict, message: str, history: list[dict], all_names: list[str],
          allowed_names: set[str]) -> list[str]:
    source = json.dumps(facts) + " " + message + " " + " ".join(t["text"] for t in history)
    errs = ["garbled answer"] if garbled(reply.answer) else []
    if _GENDERED.search(reply.answer):
        errs.append("assumed someone's gender")
    errs += [f"number not in data: {n:g}" for n in sorted(_nums(reply.answer) - _nums(source))]
    errs += unit_errors(reply.answer, facts, message + " " + " ".join(t["text"] for t in history))
    errs += person_unit_errors(reply.answer, facts)
    errs += [f"names a destination it has no data for: {n}" for n in all_names
             if n not in allowed_names and re.search(rf"\b{re.escape(n)}\b", reply.answer)]
    return errs


async def _ask(user: str) -> Reply:
    raw = await complete(SYS_CHAT, user, 3000, schema=Reply.model_json_schema(), timeout=45)
    return Reply.model_validate_json(first_json(raw))


async def answer(message: str, history: list[dict], destinations, activities_for, origin: str | None,
                 trip_days: int, open_id=None, selected_id=None, group: dict | None = None) -> dict:
    history = history[-MAX_HISTORY:]
    focus, why = pick_focus(message, history, destinations, open_id, selected_id)
    group = group or {"available": False, "why": "Group scores are not available here."}
    group_question = re.search(GROUP_WORDS, message, re.IGNORECASE) is not None
    if not group["available"] and re.search(SCORE_WORDS, message, re.IGNORECASE):
        return {"source": "notice", "answer": group["why"], "found": False, "destinations": [], "errors": []}
    facts: dict = {}
    if why == "destinations_discussed_earlier" and len(focus) > MAX_FOCUS:
        facts[why] = catalogue(focus, origin)
    elif focus:
        facts[why] = [destination_facts(d, activities_for(d.id), origin, trip_days) for d in focus]
    allowed = {d.name for d in focus}
    matches = None
    looks_elsewhere = re.search(r"\b(other|else|elsewhere|anywhere|which (destinations?|places?|cities|city)"
                                r"|where (can|could|should|to))\b", message, re.IGNORECASE)
    searchable = why not in {"destinations_asked_about", "destination_being_viewed"} or looks_elsewhere
    f = search_filter(message) if searchable else {}
    if f:
        if why == "group_chosen_destination":
            facts.pop(why, None)
            allowed = set()
        matches = apply_filter(destinations, f, origin)
        facts["search"] = {"filter_applied": f, "match_count": len(matches),
                           "matching_destinations": catalogue(matches, origin)}
        allowed |= {d.name for d in matches}
    elif why in {"", "group_chosen_destination"} and not (group_question and group["available"]):
        facts["all_destinations"] = catalogue(destinations, origin)
        allowed |= {d.name for d in destinations}

    if group["available"]:
        ranked, names, limits = group["ranked"], group["names"], group["limits"]
        position = {sd.destination.id: i for i, sd in enumerate(ranked)}
        detailed = [d for d in focus if d.id in position] if len(focus) <= MAX_FOCUS else []
        if detailed:
            facts["group_view_of_" + why] = {
                d.name: destination_group_view(ranked[position[d.id]], position[d.id] + 1, len(ranked),
                                               group["rule"], limits, names)
                for d in detailed}
        if group_question:
            facts["group_overview"] = group_overview(ranked, group["rule"])
            allowed |= {r["destination"] for r in facts["group_overview"]["top_destinations"]}
            allowed |= {r["destination"] for r in facts["group_overview"]["most_contested_destinations"]}
    else:
        facts["group_scores"] = {"available": False, "why": group["why"]}
    facts["trip_days"] = trip_days
    if origin:
        facts["your_city"] = origin

    user = json.dumps({"facts": facts, "conversation": history, "question": message})
    errs: list[str] = []
    for _ in range(2):
        try:
            reply = await _ask(user)
        except ValidationError:
            errs = ["bad reply"]
            continue
        except Exception as e:
            errs = [f"llm error: {type(e).__name__}"]
            break
        people = list(group["names"].values()) if group["available"] else []
        reply.answer = neutral_pronouns(reply.answer, people)
        errs = check(reply, facts, message, history, [d.name for d in destinations], allowed)
        if matches and not reply.found:
            errs.append("said it found nothing, but the search has matches")
        if not errs:
            return {"source": "llm", "answer": reply.answer, "found": reply.found,
                    "destinations": [d.name for d in focus], "errors": []}
    return {"source": "none", "answer": NO_ANSWER, "destinations": [], "errors": errs}
