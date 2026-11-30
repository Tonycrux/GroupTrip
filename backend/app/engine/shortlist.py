"""Pick candidates that are good AND varied (maximal marginal relevance)."""


def _similarity(a, b) -> float:
    acts_a = {x.lower() for x in a.activities}
    acts_b = {x.lower() for x in b.activities}
    union = acts_a | acts_b
    overlap = len(acts_a & acts_b) / len(union) if union else 0.0
    return (
        0.4 * overlap
        + 0.3 * (a.climate.lower() == b.climate.lower())
        + 0.2 * (a.dest_type.lower() == b.dest_type.lower())
        + 0.1 * (a.country.lower() == b.country.lower())
    )


def diverse_shortlist(scored: list, k: int = 6, lam: float = 0.4) -> list:
    """scored: [(destination, group_score 0-100)]. Higher lam = more variety."""
    pool = sorted(scored, key=lambda x: x[1], reverse=True)
    chosen: list = []
    while pool and len(chosen) < k:
        def value(item):
            dest, score = item
            penalty = max((_similarity(dest, c) for c, _ in chosen), default=0.0)
            return (1 - lam) * (score / 100) - lam * penalty

        best = max(pool, key=value)
        chosen.append(best)
        pool.remove(best)
    return [d for d, _ in chosen]