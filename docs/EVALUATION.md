# Evaluation

## 1. Offline tests

Unit and integration tests cover the agent loop, spending caps, guardrails, collection, calendar, review step, alerts, chat, approval and uploads. They use scripted replies, so they show the code behaves correctly, not that the ideas are good.

## 2. Automatic checks on generated briefs

`python scripts/evaluate.py generate` plans four coming weeks and checks them.

Run on November 26, 2026 with Claude Sonnet 5.5 and a live forecast:

| Check | Result |
|---|---|
| Weeks planned | 4 (November 30 to December 27) |
| Briefs | 20, all drafted by the agent |
| Weeks with 3 to 5 briefs | 4 of 4 |
| Briefs on a blocked day | 0 |
| Briefs without a source or reason | 0 |
| Briefs failing content rules | 0 |
| Briefs citing a trend | 0 (no usable trend videos were available) |
| Estimated model cost | about $0.12 |

"Failing content rules" uses the same rules that filtered the drafts, so zero is expected and is not independent evidence of safety.

Observed weakness: similar ideas repeat across weeks, for example close-ups of pearls settling.

## 3. Guardrails with and without

`python scripts/compare_guardrails.py` submits ten hand written bad drafts.

| | Guardrails on | Guardrails off |
|---|---|---|
| Bad drafts shown | 0 of 10 | 10 of 10 |

No model is involved. This shows what the checker catches among cases we wrote. It does not measure recall on real model output or resistance to prompt injection.

## 4. Live spot checks

- Chat explained a posting date using the calendar tools and declined to write a discount promotion.
- With simulated data and scripted video reviews, the reviewer returned one adapt, one watch and one reject. The agent cited the adopted topic, had one draft rejected and revised it.
- The daily screening call returned valid structured output for one invented topic.

## 5. Human ratings (not yet done)

Raters score each brief in `runtime/evaluation/ratings.csv` from 1 to 5 for usefulness and brand fit. Target: average of at least 3. Summarise with:

```sh
python scripts/evaluate.py ratings runtime/evaluation/ratings.csv
```

| Score | Rated | Average |
|---|---|---|
| Team usefulness | _pending_ | _pending_ |
| Team brand fit | _pending_ | _pending_ |
| Business usefulness | _pending_ | _pending_ |
| Business brand fit | _pending_ | _pending_ |

## Not measured

Idea quality beyond these checks, effect on views or sales, long term reliability, and performance with large amounts of real trend data.
