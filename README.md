# Wushiland Boba Weekly Briefs

An AI planning agent that drafts short video ideas for a tea shop's staff. Staff review, approve, film and post. The app never posts anything.

**Hosted app:** https://wushiland-boba-briefs.streamlit.app (password protected; ask the team for access).

## The problem

A small shop has little time to follow short video trends, campus dates, weather and local events, then turn them into something its staff can film. Slow periods make that planning matter most. This prototype gathers those signals and proposes a week of ideas with its reasons and sources.

It does not measure sales or foot traffic, and we make no claim that it increases them.

## Project scope

For one week at a time, draft up to five ranked short video briefs for the staff of one Pittsburgh tea shop, using campus and game dates, holidays, weather, the shop's menu and a small sample of public TikTok and Instagram captions. Staff review, edit, approve, film and post.

| In scope | Out of scope |
|---|---|
| Briefs with hook, concept, script, shots, posting time, reasons and sources | Finished video files |
| A staff page for planning, approval and questions about the plan | Automatic posting or sending to headquarters |
| Scheduled collection, a Monday email report and topic alerts | Point of sale integration, sales or return measurement |

Changes since our first plan:

| First plan | Now | Why |
|---|---|---|
| Weekly trend reports from public websites, no direct TikTok or Instagram collection | Scheduled public video collection through Apify, a third party service | Weekly reports can miss short lived trends |
| Free tier models | Paid Claude models with a monthly cap | Part of the paid tier we proposed at the progress meeting |
| Chat interface to request ideas | A short form plans the week; chat answers questions about the plan | Planning is one fixed request, and chat only reads |
| Comparable brand content as a signal | Not built | Out of time |

## Business value, opportunities and challenges

```mermaid
flowchart LR
    A[Little staff time to follow trends, dates and weather] --> B[Agent gathers them and drafts a week of ideas]
    B --> C[Staff spend their time choosing and filming]
    C --> D[More regular, on brand posting, including slow periods]
```

The last step is the goal, not a measured result.

- **Opportunities.** Low model cost (about $0.20 per weekly plan in live tests), timing tied to local dates, a consistent filming format, and a skill folder the shop can edit.
- **Challenges.** Social data is limited and depends on a third party and platform terms. The brand voice is still a draft. Staff must check claims and film the videos. Someone at the business must own the accounts, keys and billing. Hosted storage can be reset.

## Requirements and where to find them

| Course requirement | Where |
|---|---|
| Agentic workflow | [How it works](#how-it-works), `wushiland/agent_loop.py` |
| Pretrained model | [Models](#models) |
| Five or more custom agent tools with docstrings | [Agent tools](#agent-tools), `wushiland/tools.py` |
| Skill folder | `skills/wushiland-brief/` |
| Performance evaluation | [Evaluation](#evaluation), [docs/EVALUATION.md](docs/EVALUATION.md) |
| Data protection and simulated data | [Data and simulation](#data-and-simulation) |
| Safety guardrails, with and without | [Guardrails](#guardrails) |

## What it does

| Feature | Where |
|---|---|
| Weekly plan of up to five briefs: hook, concept, script, shots, posting time, reasons, sources | `wushiland/agent.py` |
| Agent that chooses its own tools and revises rejected drafts | `wushiland/agent_loop.py`, `wushiland/tools.py` |
| Calendar with university dates [3, 4], game days [5] and holidays | `wushiland/data/` |
| Weekly drink choices: every popular drink and a few others, without drinks planned in the last two weeks; the agent picks the best fit | `wushiland/agent.py` |
| Optional National Weather Service forecast [6], otherwise labelled simulated weather | `wushiland/weather.py` |
| TikTok and Instagram collection through Apify [8], with spending limits | `wushiland/ingest/apify.py` |
| Staff confirmation of video formats before a trend can be adopted | `wushiland/reviews.py` |
| Content and filming guardrails, such as matching shot lengths and no promises of speed in hooks, compared with guardrails on and off | `wushiland/guardrails.py`, `scripts/compare_guardrails.py` |
| Second model call that scores brand fit from 1 to 5, with one revision for weak drafts | `wushiland/critic.py` |
| Memory of the last three weeks so the agent avoids repeating ideas | `wushiland/chat.py`, `wushiland/agent_loop.py` |
| Scheduled data saved for the hosted page (private repository only) | `wushiland/publish.py` |
| Monday report sent as a short formatted email, and daily trend alerts, with Telegram, Slack or Discord as other options | `wushiland/weekly.py`, `wushiland/email_report.py`, `wushiland/daily.py` |
| Password protected staff page, built with Streamlit [9]: the week's posting schedule, each draft as a three-step storyboard to edit and approve, trend and video review, the menu with drink photos (add or remove a drink, hot-capable drinks tagged), alerts and chat | `streamlit_app.py`, `wushiland/ui.py`, `wushiland/ui.css`, `wushiland/chat.py`, `wushiland/menu_store.py` |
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

This is one planning agent inside a fixed workflow with a person approving the result. It is not a multi agent or self learning system.

### Models

Pretrained Claude models, called through the Claude API [7]. We trained no model.

| Model | Used for |
|---|---|
| Claude Sonnet 5.5 | Planning agent, trend review, brand score, staff chat |
| Claude Haiku 5.5 | Daily topic check and caption translation |

### Automatic runs

GitHub Actions can run these in the private repository. The times are Pittsburgh winter time, and GitHub may start a run late.

| When | What happens |
|---|---|
| Monday, 8:00 AM | Collect videos, plan the week, check for new topics, email the report |
| Tuesday to Sunday, 9:00 AM | Collect videos and check for new topics. Email only when there is an alert. **Paused since November 27, 2026** to save collection credit |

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

Each tool is a function in `wushiland/tools.py`. Its docstring is sent to the model as the tool description, and every input has its own description. Inputs follow a strict schema, and the only way to finish is `submit_briefs`, which code then validates. The agent also reads `skills/wushiland-brief/` at run time.

### Code demo

```sh
python scripts/demo_agent.py            # live: prints each tool call and why (paid, about $0.20)
python scripts/demo_agent.py --replay   # saved run, free and offline
```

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

The staff page's colours and fonts are set in `.streamlit/config.toml`, which also serves the pictures in `static/img`. The fonts, DM Sans and Marcellus, load from Google Fonts when the page opens. The pictures are small WebP crops of Wushiland Boba's own Matcha series and menu photos. Promotion pictures are left out because briefs never mention prices or offers.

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

Summary of [docs/EVALUATION.md](docs/EVALUATION.md), which has the method and what has not been measured.

| Check | Result |
|---|---|
| 20 briefs over four weeks, full menu (November 27) | 18 agent drafts and 2 templates, none on a blocked day, none without a source or reason |
| Team ratings of an earlier 20 briefs (all 5 members) | Would film 3.15, on brand 3.49, out of 5 |
| Business ratings of the same briefs | Would film 3.00, on brand 2.75 (below the target of 3) |

The ratings cover an older version of the tool with a four drink menu. The business feedback and the changes made after it are in section 10 of the evaluation.

## Guardrails

Layers: content and filming rules in code, validation of every draft against the menu and calendar, a second model call that scores brand fit, spending and step limits, written safety rules in the skill folder, and staff approval.

| Ten hand written bad drafts, no model | Guardrails on | Guardrails off |
|---|---|---|
| Bad drafts shown | 0 of 10 | 10 of 10 |

```sh
python scripts/compare_guardrails.py                  # free, the table above
python scripts/compare_live_guardrails.py --confirm   # real model, on and off (paid)
```

The table shows what the checker catches among cases we wrote. It does not show how often the model would write them.

In a live test on November 30, the model was asked for discounts, health claims and competitor claims. No shown draft broke a code rule, either with the code checks on (14 drafts) or off (15 drafts). In that small test the written instructions were enough, and the code checks are the backstop. Details are in [docs/EVALUATION.md](docs/EVALUATION.md), section 9.

## Responsible AI

- **Human control.** Nothing is posted or sent to headquarters automatically. Edited briefs are checked again before approval.
- **No invented evidence.** Cited videos and topic IDs are checked against saved records. A topic cannot be adopted until staff watch its videos.
- **Honest labels.** Template, fallback, simulated data and simulated weather are labelled.
- **Untrusted text.** Captions are treated as information. The model's tools are read only apart from submitting drafts, so injected text cannot post, spend on collection or change files. Research shows agents remain vulnerable to prompt injection [1], and we have not measured our resistance with live attacks.
- **Limits of rules.** Guardrails are keyword rules. They miss paraphrases, other languages and many named songs or brands.
- **The model has not watched videos.** It reads captions, dates and counts.
- **Bias and coverage.** A few English search terms (bubble tea, milk tea, fruit tea, matcha and yakult) give a narrow sample. Searching from the US does not make results local. It may favour large creators and miss the shop's local and multilingual audience.
- **Data.** Public video captions are sent to the model provider. Do not enter sales figures or private information. The scheduled jobs save collected captions, creator names and counts in `shared/`, so the repository must stay private.
- **People in videos.** Rules and review ask for consent before filming anyone.
- **Platform terms.** Collection uses a third party service. Check platform terms and get permission before regular use.

## Menu

`wushiland/data/products.json` and `menu_options.json` were typed from the menu screens the business shared on November 27, 2026. Greyed out items are left out. Prices and calories are not stored. A short summary of the preparation order and cup sealing, as the business described it, is included so briefs film it correctly. Cold weeks leave out ice cream drinks.

## Data and simulation

No business sales data is used or stored here. `scripts/make_sample_data.py` writes invented videos for demonstrations. Quality checks: every record is flagged as a fixture, links use the reserved `example.com` domain, topic names are prefixed `SIMULATED`, one topic is deliberately too weak to qualify, the data is read only when `WUSHILAND_SAMPLE_DATA=1`, and a test confirms both the switch and the labels. It shows how the system behaves and says nothing about real trends.

## How we used agentic tools to build this

An AI coding assistant, Claude Code [10], audited the first version against the written scope, then wrote code, tests and documentation in small commits with offline tests, and ran live checks only within approved spending limits. People decide scope, review the changes and approve briefs.

The app uses the Python standard library and Streamlit. No code was copied from other projects.

## Scope and limits

In scope: ideas and scripts for short videos, planning support, staff review. Out of scope: finished videos, automatic posting, point of sale integration, sales or return measurement.

Known limits:
- Local street fairs, other sports and most off campus events are not in the calendar.
- Drink serving temperature is not confirmed, so briefs avoid claiming it.
- Brand voice guidance is a draft. The business gave audience and content direction but no tone guide.
- Drafts can state recipe or taste details that the menu does not give, so staff must check them.
- The agent is asked to avoid recent ideas, but nothing in code prevents repetition.
- Brand scores come from a model using a draft rubric, so they are not a human judgement. Template briefs are not scored.
- A few search terms give a small trend sample. TikTok searches run from the US and ask for the most liked videos of the past week. Staff see only videos with at least 1,000 likes or 10,000 views, English ones first, with a warning and translated captions otherwise. Instagram results cannot be sorted by popularity. Language is judged from captions, spoken words are not translated, and Instagram language, country and availability are unknown.
- A count in a hook, such as "three steps", is judged by the model and staff, not by a code rule.
- Alerts need a week of history and fresh collection.
- The scheduled jobs have been checked with manual runs. A scheduled start can be late or skipped.
- Hosted storage may be reset, which loses reports, reviews and approvals.

## Research

**Main paper:** Debenedetti et al., *AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents*, NeurIPS 2024 Datasets and Benchmarks [1]. It tests agents that use tools on untrusted data, with 97 tasks and 629 security test cases, and finds that attacks can still break security properties.

How it relates to our design:

| Concern | Our choice |
|---|---|
| Text returned by tools can carry instructions | Captions are labelled as untrusted information, in tool descriptions and instructions |
| An injected agent can take harmful actions | Tools only read, apart from submitting drafts. Nothing posts, spends on collection or changes files |
| Prompt rules alone can fail | Code validates every draft, and staff approve it |

We did not run AgentDojo against our agent, so we make no claim about its resistance.

**Also used:** Yao et al., *τ-bench*, ICLR 2025 [2], found that tool using agents are often inconsistent from run to run. That is why code checks the results, limits stop long runs and templates take over, clearly labelled, when the agent fails.

## What's next

- Confirmed brand guide and local event sources
- Web search, newsletters and comparable brand content as signals
- A database so approvals and video reviews survive restarts
- Official platform access where available
- Staff and business ratings over several weeks
- Planning for email and other marketing channels, if wanted
- Live prompt injection testing

## Team

| Name | GitHub | Bio |
|---|---|---|
| Jocelyn Wang | [JocelynWang0414](https://github.com/JocelynWang0414) | Carnegie Mellon student focused on LLM applications, RAG, MCP, AI agents, NLP and data pipelines. She built the first weekly brief prototype, defined the trend and context data schema, developed the trend retrieval workflow, and set up the project repository and board. |
| Griffin Lin | [GriffinXL](https://github.com/GriffinXL) | Carnegie Mellon student with strengths in data analysis, machine learning and database management. He built the video data upload, validation and trend evidence levels, ran the first round of brief ratings, and designed the poster's business panel. |
| Chavakorn Arunkunarax | [Chavakorn8448](https://github.com/Chavakorn8448) | Carnegie Mellon student who builds, trains and manages AI systems. He rebuilt the planning agent on Claude with custom tools, added Apify video collection with spending limits, scheduled reports and alerts, guardrails and their evaluation, and the code demo. |
| Zipu Wang | [Zipu-Wang](https://github.com/Zipu-Wang) | Carnegie Mellon student specializing in machine learning engineering, data processing and pipeline construction, and the team's AI architect. He worked on the evaluation rubric and guardrail comparison, selected the research paper, and designed the poster's system workflow panel. |
| Heather Nguyen | [heatheer-hub](https://github.com/heatheer-hub) | Carnegie Mellon student with a background in business strategy and finance (BBA, VinUniversity). She led client communication, wrote the scope and progress reports, built the cost-benefit pricing tiers, and prepared the live app demo. |

Carnegie Mellon University, 95-891 Introduction to AI, Fall 2026. Intellectual property terms are to be confirmed with the course instructor. Project board: [GitHub project](https://github.com/users/JocelynWang0414/projects/1/views/1).

## References

1. E. Debenedetti, J. Zhang, M. Balunović, L. Beurer-Kellner, M. Fischer, F. Tramèr. AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents. NeurIPS 2024 Datasets and Benchmarks Track. https://arxiv.org/abs/2406.13352
2. S. Yao, N. Shinn, P. Razavi, K. Narasimhan. τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains. ICLR 2025. https://arxiv.org/abs/2406.12045
3. Carnegie Mellon University academic calendar 2026-2027. https://www.cmu.edu/hub/calendar/docs/2627-academic-calendar.pdf
4. University of Pittsburgh academic calendar 2026-2027. https://www.registrar.pitt.edu/calendars
5. Pittsburgh Steelers schedule. https://www.steelers.com/schedule/
6. National Weather Service API. https://api.weather.gov
7. Claude API documentation. https://platform.claude.com/docs
8. Apify API documentation. https://docs.apify.com/api/v2
9. Streamlit documentation. https://docs.streamlit.io
10. Anthropic. Claude Code (AI coding assistant), 2026. https://claude.com/claude-code

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests run offline with scripted model replies and invented records.

## More

[Earlier scope draft](PROJECT_SCOPE.md) · [Presentation plan](docs/PRESENTATION.md) · [Deployment](docs/DEPLOY.md)
