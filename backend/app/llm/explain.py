import hashlib, json, re
from pydantic import BaseModel, ValidationError
from app.llm.client import complete, first_json
from app.llm.prompts import SYS_EXPLAIN

class MemberLine(BaseModel):
    member: str
    line: str

class Explanation(BaseModel):
    headline: str
    per_member: list[MemberLine]

_NUM = re.compile(r"\d+(?:\.\d+)?")
def _nums(text: str) -> set[float]:
    return {float(x) for x in _NUM.findall(text.replace(",", ""))}

def build_input(dest, scored, conflicts, group_score, rule_text, names) -> dict:
    return {
        "destination": dest.name,
        "ranking_rule": rule_text,
        "group_score": round(group_score),
        "estimated_cost": round(dest.est_cost),
        "travel_time_note": "Distance-based estimates; not actual flights or schedules",
        "members": [{"member": s.member_name, "origin": s.origin,
                     "estimated_travel_hours": s.travel_time_hours, "score": round(s.score),
                     "problems": s.reasons} for s in scored],
        "conflicts": [{"kind": c.kind, "topic": c.subject, "summary": c.summary,
                       "wanted_by": [names[i] for i in c.wanted_by],
                       "avoided_by": [names[i] for i in c.avoided_by]} for c in conflicts],
    }

def validate(raw: str, inp: dict, other_destinations: list[str]):
    raw = first_json(raw)
    try:
        out = Explanation.model_validate_json(raw)
    except ValidationError:
        return None, ["not valid JSON for the schema"]
    errs = []
    if {p.member for p in out.per_member} != {m["member"] for m in inp["members"]}:
        errs.append("member list does not match")
    text = out.headline + " " + " ".join(p.line for p in out.per_member)
    errs += [f"number not in input: {n:g}" for n in sorted(_nums(text) - _nums(json.dumps(inp)))]
    errs += [f"mentions another destination: {d}" for d in other_destinations
             if re.search(rf"\b{re.escape(d)}\b", text, re.IGNORECASE)]
    errs += _invented_dislikes(out, inp)
    return (None if errs else out), errs

_DISLIKE = re.compile(r"\b(dislik|avoid|hate)", re.IGNORECASE)

def _invented_dislikes(out: Explanation, inp: dict) -> list[str]:
    # The model reads "not in preferred climates" as a dislike; only stated dislikes count.
    avoiders = {n for c in inp["conflicts"] for n in c["avoided_by"]}
    avoiders |= {m["member"] for m in inp["members"]
                 if any("dislike" in p for p in m["problems"])}
    errs = [f"invented dislike for {p.member}" for p in out.per_member
            if _DISLIKE.search(p.line) and p.member not in avoiders]
    if _DISLIKE.search(out.headline) and not avoiders:
        errs.append("invented dislike in headline")
    return errs

def template(inp: dict) -> Explanation:
    return Explanation(
        headline=f"{inp['destination']} scores {inp['group_score']}/100 for the group.",
        per_member=[MemberLine(member=m["member"],
                               line=(m["problems"][0] if m["problems"] else "No problems flagged.")
                                    + f" Score {m['score']}.") for m in inp["members"]])

_cache: dict[str, dict] = {}   # move to a SQLite table so the study sees identical text

async def explain(inp: dict, other_destinations: list[str]) -> dict:
    key = hashlib.sha256(json.dumps(inp, sort_keys=True).encode()).hexdigest()
    if key in _cache:
        return _cache[key]
    try:
        out, errs = validate(await complete(SYS_EXPLAIN, json.dumps(inp)), inp, other_destinations)
    except Exception as e:                     # timeout, rate limit, no key
        out, errs = None, [f"llm error: {type(e).__name__}"]
    result = {"source": "llm" if out else "template", "errors": errs,
              **(out or template(inp)).model_dump()}
    if out:
        _cache[key] = result                   # never cache fallbacks
    return result