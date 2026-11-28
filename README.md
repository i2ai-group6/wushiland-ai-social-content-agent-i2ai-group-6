# Wushiland Boba Weekly Briefs

An AI planning agent that drafts short video ideas for a tea shop's staff. Staff review, approve, film and post. The app never posts anything.

**Hosted app:** https://wushiland-boba-briefs.streamlit.app (password protected; ask the team for access).

## The problem

A small shop has little time to follow short video trends, campus dates, weather and local events, then turn them into something its staff can film. Slow periods make that planning matter most. This prototype gathers those signals and proposes a week of ideas with its reasons and sources.

It does not measure sales or foot traffic, and we make no claim that it increases them.

## What it does

| Feature | Where |
|---|---|
| Weekly plan of up to five briefs: hook, concept, script, shots, posting time, reasons, sources | `wushiland/agent.py` |
| Agent that chooses its own tools and revises rejected drafts | `wushiland/agent_loop.py`, `wushiland/tools.py` |
| Calendar with university dates, game days and holidays | `wushiland/data/` |
| Optional National Weather Service forecast, otherwise labelled simulated weather | `wushiland/weather.py` |
| TikTok and Instagram collection through Apify, with spending limits | `wushiland/ingest/apify.py` |
| Staff confirmation of video formats before a trend can be adopted | `wushiland/reviews.py` |
| Content and filming guardrails, such as matching shot lengths and no promises of speed in hooks, compared with guardrails on and off | `wushiland/guardrails.py`, `scripts/compare_guardrails.py` |
| Second model call that scores brand fit from 1 to 5, with one revision for weak drafts | `wushiland/critic.py` |
| Memory of the last three weeks so the agent avoids repeating ideas | `wushiland/chat.py`, `wushiland/agent_loop.py` |
| Scheduled data saved for the hosted page (private repository only) | `wushiland/publish.py` |
| Monday report sent as a short formatted email, and daily trend alerts, with Telegram, Slack or Discord as other options | `wushiland/weekly.py`, `wushiland/email_report.py`, `wushiland/daily.py` |
| Password protected staff page with approval and chat | `streamlit_app.py`, `wushiland/chat.py` |
| Evaluation script and rating sheet | `scripts/evaluate.py` |

## How it works

```mermaid
flowchart TD
    A[Daily Apify collection] --> B[Saved video evidence]
    B --> C[Code filters evidence and adds blockers]
    C --> D[Claude reviews topics: adapt, watch or reject]
    E[Calendar, weather, menu] --> F
    D --> F[Agent: Claude chooses tools and drafts briefs]
    G[Skill folder] --> F
    F -->|submit| H[Code checks products, dates, sources and content rules]
    H -->|rejected, once| F
    H --> M[Second model call scores brand fit]
    M -->|2 or lower, once| F
    M --> I[Staff page and weekly report]
    I --> J[Staff edit and approve]
    J --> K[Download for headquarters]
```

The model decides what to look up and what to propose. Code decides what is allowed: it filters evidence, picks posting times, validates every draft, limits cost and blocks unsupported trend claims. If the model fails, the output uses templates and says so.

### Automatic runs

GitHub Actions runs these in the private repository. The times are Pittsburgh winter time, and GitHub may start a run late.

| When | What happens |
|---|---|
| Monday, 8:00 AM | Collect videos, plan the week, check for new topics, email the report |
| Tuesday to Sunday, 9:00 AM | Collect videos and check for new topics. Email only when there is an alert |

Results are saved to `shared/` on `main`, and the hosted page updates from there. Alerts start after one week of history.

### Agent tools

| Tool | Purpose |
|---|---|
| `get_calendar_context` | Events and holidays in the week |
| `get_weather_outlook` | Forecast or simulated weather, and likely audience |
| `get_menu_products` | The only products that may be featured |
| `get_trend_evidence` | Reviewed topics with blockers and sample metrics |
| `check_event_conflicts` | Whether a date is blocked |
| `get_posting_window` | Eligible posting dates |
| `check_brand_and_safety` | Content rule check on a draft |
| `submit_briefs` | Hand drafts to validation |

Each tool has a description written for the model in `wushiland/tools.py`. The agent also reads `skills/wushiland-brief/` at run time.

## Quick start

Python 3.10 or newer.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
touch .env            # creates it if missing, never overwrites
```

Put these in `.env`, which Git ignores:

```
ANTHROPIC_API_KEY=
APIFY_TOKEN=
APP_PASSWORD=
WUSHILAND_EMAIL_FROM=
WUSHILAND_EMAIL_PASSWORD=
WUSHILAND_EMAIL_TO=
WUSHILAND_WEBHOOK_URL=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
WUSHILAND_LIVE_WEATHER=1
```

Then:

```sh
set -a; . ./.env; set +a
streamlit run streamlit_app.py              # staff page
python -m wushiland.weekly                  # this week's report
python -m wushiland.ingest.apify            # collection plan and cost
python -m wushiland.ingest.apify --confirm  # collect (spends credit)
python -m wushiland.daily                   # daily alert check
python -m wushiland.chat                    # chat in the terminal
```

Without a model key everything still runs and produces labelled templates.

Deployment and scheduling steps are in [docs/DEPLOY.md](docs/DEPLOY.md).

## Cost controls

| Control | Default |
|---|---|
| Monthly model cap, checked before every call (`WUSHILAND_MONTHLY_CAP_USD`) | $50 |
| One agent run: model calls, tool calls, time and cost | 12, 30, 7 minutes, $2 |
| Monthly collection cap (`WUSHILAND_APIFY_MONTHLY_CAP_USD`) | $5 |
| Staff page daily plans and chat questions | 10 and 40 |

In live tests on Claude Sonnet 5.5 with collected videos, one weekly plan cost about $0.20. These caps cover only this copy of the app, so also set limits in the provider accounts.

## Evaluation

See [docs/EVALUATION.md](docs/EVALUATION.md) for method, results and what has not been measured.

## Responsible AI

- **Human control.** Nothing is posted or sent to headquarters automatically. Edited briefs are checked again before approval.
- **No invented evidence.** Cited videos and topic IDs are checked against saved records. A topic cannot be adopted until staff watch its videos.
- **Honest labels.** Template, fallback, simulated data and simulated weather are labelled.
- **Untrusted text.** Captions are treated as information. The model's tools are read only apart from submitting drafts, so injected text cannot post, spend on collection or change files. Research shows agents remain vulnerable to prompt injection (Debenedetti et al., 2024), and we have not measured our resistance with live attacks.
- **Limits of rules.** Guardrails are keyword rules. They miss paraphrases, other languages and many named songs or brands.
- **The model has not watched videos.** It reads captions, dates and counts.
- **Bias and coverage.** A few English search terms give a narrow sample. Searching from the US does not make results local. It may favour large creators and miss the shop's local and multilingual audience.
- **Data.** Public video captions are sent to the model provider. Do not enter sales figures or private information. The scheduled jobs save collected captions, creator names and counts in `shared/`, so the repository must stay private.
- **People in videos.** Rules and review ask for consent before filming anyone.
- **Platform terms.** Collection uses a third party service. Check platform terms and get permission before regular use.

## Menu

`wushiland/data/products.json` and `menu_options.json` were typed from the menu screens the business shared on November 27, 2026. Greyed out items are left out. Prices and calories are not stored. Cold weeks leave out ice cream drinks.

## Data and simulation

No business sales data is used or stored here. `scripts/make_sample_data.py` writes invented videos for demonstrations. Quality checks: every record is flagged as a fixture, links use the reserved `example.com` domain, topic names are prefixed `SIMULATED`, one topic is deliberately too weak to qualify, the data is read only when `WUSHILAND_SAMPLE_DATA=1`, and a test confirms both the switch and the labels. It shows how the system behaves and says nothing about real trends.

## How we used agentic tools to build this

An AI coding assistant (Claude Code) audited the first version against the written scope, then built features in small commits with offline tests, and ran live checks only within approved spending limits. People decide scope, review the changes and approve briefs.

## Scope and limits

In scope: ideas and scripts for short videos, planning support, staff review. Out of scope: finished videos, automatic posting, point of sale integration, sales or return measurement.

Known limits:
- Local street fairs, other sports and most off campus events are not in the calendar.
- Drink serving temperature is not confirmed, so briefs avoid claiming it.
- Brand voice guidance is a draft. The business gave audience and content direction but no tone guide.
- Drafts can state recipe or taste details that the menu does not give, so staff must check them.
- The agent is asked to avoid recent ideas, but nothing in code prevents repetition.
- Brand scores come from a model using a draft rubric, so they are not a human judgement. Template briefs are not scored.
- A few search terms give a small trend sample. TikTok searches run from the US and English videos are shown first, with a warning and translated captions otherwise. Language is judged from captions, spoken words are not translated, and Instagram language, country and availability are unknown.
- A count in a hook, such as "three steps", is judged by the model and staff, not by a code rule.
- Alerts need a week of history and fresh collection.
- The scheduled jobs have been checked with manual runs. A scheduled start can be late or skipped.
- Hosted storage may be reset, which loses reports, reviews and approvals.

## What's next

- Confirmed brand guide and local event sources
- Web search for local events
- A database so approvals and video reviews survive restarts
- Official platform access where available
- Staff and business ratings over several weeks
- Planning for email and other marketing channels, if wanted
- Live prompt injection testing

## Team

| Name | GitHub | Bio |
|---|---|---|
| Jocelyn Wang | [JocelynWang0414](https://github.com/JocelynWang0414) | _to be added_ |
| Griffin Lin | [GriffinXL](https://github.com/GriffinXL) | _to be added_ |
| Chavakorn Arunkunarax | [Chavakorn8448](https://github.com/Chavakorn8448) | _to be added_ |
| Zipu Wang | [Zipu-Wang](https://github.com/Zipu-Wang) | _to be added_ |
| Heather Nguyen | [heatheer-hub](https://github.com/heatheer-hub) | _to be added_ |

Carnegie Mellon University, 95-891 Introduction to AI, Fall 2026. Intellectual property terms are to be confirmed with the course instructor. Project board: [GitHub project](https://github.com/users/JocelynWang0414/projects/1/views/1).

## References

1. E. Debenedetti, J. Zhang, M. Balunović, L. Beurer-Kellner, M. Fischer, F. Tramèr. AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents. 2024. https://arxiv.org/abs/2406.13352
2. S. Yao, N. Shinn, P. Razavi, K. Narasimhan. τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains. 2024. https://arxiv.org/abs/2406.12045
3. Carnegie Mellon University academic calendar 2026-2027. https://www.cmu.edu/hub/calendar/docs/2627-academic-calendar.pdf
4. University of Pittsburgh academic calendar 2026-2027. https://www.registrar.pitt.edu/calendars
5. Pittsburgh Steelers schedule. https://www.steelers.com/schedule/
6. National Weather Service API. https://api.weather.gov
7. Claude API documentation. https://platform.claude.com/docs
8. Apify API documentation. https://docs.apify.com/api/v2
9. Streamlit documentation. https://docs.streamlit.io

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests run offline with scripted model replies and invented records.

## More

[Project scope](PROJECT_SCOPE.md) (written before the scope grew to include daily collection) · [Presentation plan](docs/PRESENTATION.md)
