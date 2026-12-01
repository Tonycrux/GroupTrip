import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.llm.client import complete, first_json
from app.llm.explain import _nums
from app.llm.parse import ParsedCondition, _grounded
from app.llm.prompts import SYS_REVIEW

VOTE = {"interested": "like", "interested_if": "conditional", "not_interested": "dislike"}
_COUNT = {"like": "likes", "dislike": "dislikes", "conditional": "conditional"}
_cache: dict[str, "Out"] = {}


class Item(BaseModel):
    member: str
    destination: str
    reason: Literal["price", "flight_time", "climate", "activities", "other"]
    limit: ParsedCondition | None = None


class Theme(BaseModel):
    theme: str
    members: list[str]


class Out(BaseModel):
    headline: str
    themes: list[Theme] = []
    comments: list[Item] = []


def _validate(raw: str, inp: dict, others: list[str]):
    raw = first_json(raw)
    try:
        out = Out.model_validate_json(raw)
    except ValidationError:
        return None, ["not valid JSON for the schema"]
    errs: list[str] = []
    text_of = {(c["member"], c["destination"]): c["comment"] for c in inp["comments"]}
    names = {c["member"] for c in inp["comments"]}
    seen = set()
    for it in out.comments:
        key = (it.member, it.destination)
        if key not in text_of:
            errs.append(f"unknown comment: {it.member} / {it.destination}")
            continue
        seen.add(key)
        if it.limit and it.limit.value in (None, ""):
            it.limit = None
        if it.limit:
            if not _grounded(it.limit, text_of[key]):
                errs.append(f"limit not stated by {it.member}")
            elif it.limit.type in {"budget", "travel_time"}:
                it.limit.operator = "<="
    if seen != set(text_of):
        errs.append("a comment is missing")
    for t in out.themes:
        if len(set(t.members)) < 2 or not set(t.members) <= names:
            errs.append(f"bad theme members: {t.theme}")
    text = out.headline + " " + " ".join(t.theme for t in out.themes)
    errs += [f"number not in input: {n:g}" for n in sorted(_nums(text) - _nums(json.dumps(inp)))]
    errs += [f"mentions another destination: {d}" for d in others
             if re.search(rf"\b{re.escape(d)}\b", text, re.IGNORECASE)]
    return (None if errs else out), errs


def _template(inp: dict) -> Out:
    likes = sum(t["likes"] for t in inp["tallies"])
    dislikes = sum(t["dislikes"] for t in inp["tallies"])
    return Out(
        headline=f"{likes} likes and {dislikes} dislikes across {len(inp['tallies'])} destinations.",
        comments=[Item(member=c["member"], destination=c["destination"], reason="other")
                  for c in inp["comments"]],
    )


async def summarize_review(rows: list[dict], shortlist: list[str], others: list[str]) -> dict:
    tallies = {n: {"destination": n, "likes": 0, "dislikes": 0, "conditional": 0, "skips": 0}
               for n in shortlist}
    for r in rows:
        tallies[r["destination"]][_COUNT.get(r["vote"], "skips")] += 1
    comments = [r for r in rows if r["comment"]]
    inp = {
        "tallies": list(tallies.values()),
        "comments": [{"member": r["member"], "destination": r["destination"],
                      "vote": r["vote"], "comment": r["comment"][:300]} for r in comments],
    }

    out, errs = None, []
    if comments:
        key = hashlib.sha256(json.dumps(inp, sort_keys=True).encode()).hexdigest()
        out = _cache.get(key)
        if out is None:
            try:
                out, errs = _validate(await complete(
                    SYS_REVIEW, json.dumps(inp), 4000, schema=Out.model_json_schema(), timeout=45),
                    inp, others)
            except Exception as e:  # timeout, rate limit, bad key
                out, errs = None, [f"llm error: {type(e).__name__}"]
            if out:
                _cache[key] = out
    source = "llm" if out else "template"
    out = out or _template(inp)

    lookup = {(r["member"], r["destination"]): r for r in comments}
    items = []
    for it in out.comments:
        r = lookup[(it.member, it.destination)]
        items.append({
            "member_id": r["member_id"], "member": it.member, "destination": it.destination,
            "comment": r["comment"], "vote": r["vote"], "reason": it.reason,
            "limit": it.limit.model_dump() if it.limit else None,
        })
    return {"source": source, "errors": errs, "tallies": inp["tallies"],
            "headline": out.headline, "themes": [t.model_dump() for t in out.themes],
            "comments": items}
