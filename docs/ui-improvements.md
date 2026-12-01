# UI and review workflow changes

## Interaction design

The old comparison table is replaced with a step-based application: **Your group → Explore → Group results → Trip plan**. Member names are visible in controls, reactions use explicit labels and pressed states, the form has explicit save feedback, and optional details sit behind disclosures. Destination images occupy the top of each recommendation card. The layout uses a restrained teal/neutral palette, rounded controls and a 16px base font.

Availability and departure city are mandatory for each member before starting a review. Other preferences remain optional. Disjoint date ranges are supported; adjacent ranges for a person are merged before intersection. Shared windows must contain at least `Trip.days` inclusive days. A profile/trip-length change invalidates a review by its fingerprint.

The review shortlist is the top five non-vetoed group destinations under the strategy active at the start. It is frozen for that round so reactions do not change the set people are reviewing. Each member sees those same candidates ordered by their individual fit at the start. Final scores use the latest ratings, constraints and selected group strategy. Members must respond to all candidates; neutral is explicit and comments alone count as neutral. Existing ordinary recommendations remain available to legacy API consumers, while the new UI obtains group results from the gated review endpoint.

## Persistence

Existing `ProfileField` rows store `origin` and `availability`; no column migration is required. Date windows are validated with Pydantic and serialized as ISO dates in JSON.

New SQLModel tables:

| Table | Purpose |
| --- | --- |
| `DestinationReviewRound` | Frozen candidate IDs, each member's order, profile fingerprint, trip reference |
| `DestinationReviewResponse` | One response per round/member/destination: rating and comment |

`DestinationReviewResponse` has a unique constraint on `(round_id, member_id, destination_id)`. Saving a review response also upserts the existing `Rating`, so the established scoring engine sees it. Old rounds remain in the database; a fresh round starts with no completed responses. Historical ratings may still inform the next shortlist.

## API additions

| Endpoint | Behaviour |
| --- | --- |
| `GET /trips/{id}/review?member_id=...` | Read readiness, shared windows, member progress, ordered cards and that member's responses |
| `POST /trips/{id}/review/start` | Validate dates/origins and create or reuse a review round |
| `POST /trips/{id}/review/responses` | Validate actor/membership/candidate; persist reaction/comment and scoring rating |
| `GET /trips/{id}/review/results` | Return group recommendations and comments after all required responses |

`PATCH /trips/{id}` also checks completion before choosing a reviewed destination when a round exists. Legacy trips with no review round retain the original API behaviour. Choosing a different destination clears prior approvals. The frontend only allows the active traveller to approve the chosen destination.

Origins are converted to travel estimates by a small local coordinate lookup and a documented distance/800 + 1 hour model. Destination coordinates come from existing `data/provenance.json`. Unsupported origins are preserved but not given a fabricated estimate. Per-member origins/estimates are supplied to both score responses and the existing grounded explanation input.

## Preserved functionality

The React/Vite and FastAPI/SQLModel structure is preserved. The redesign retains the study record, study variants, strategy comparison, condition controls, vetoes, revisions, planner, approval and Groq-compatible LLM endpoints. No production deployment or GitHub write was performed as part of producing the ZIP.

See `START_HERE.md` for setup, a demonstration sequence and prototype limitations.
