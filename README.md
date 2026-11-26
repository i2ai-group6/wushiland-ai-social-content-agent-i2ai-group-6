# Wushiland Weekly Briefs

A planning agent that drafts short video briefs for staff review. Nothing is posted automatically.

## What it does

1. Loads a calendar, simulated weather, the menu and saved video evidence.
2. Asks Claude to review trend candidates.
3. Runs an agent: Claude chooses which tools to call, drafts up to five briefs and submits them.
4. Checks every draft in code. Rejected drafts go back once for revision.
5. Fills any gap with clearly labelled templates.

## Quick start

Use Python 3.10 or newer.

```sh
python -m pip install -r requirements.txt
python -m wushiland.app
```

Open the localhost address printed in the terminal, open **API connections**, enter a Claude API key and generate. On Windows, `START_APP.cmd` also starts the app. Without a key, the app produces templates.

## Weekly run

```sh
export ANTHROPIC_API_KEY=...
python -m wushiland.weekly                  # this week, starting Monday
python -m wushiland.weekly --weeks-ahead 1  # next week
```

The report is saved in `runtime/reports/`. A week that already has an agent report is not run again unless you add `--force`. Set `WUSHILAND_WEBHOOK_URL` to a Slack or Discord webhook to receive the briefs.

### Running it every Monday

`.github/workflows/weekly-report.yml` runs the report on Mondays. It stays off until all of these are true:

1. The workflow is on the default branch.
2. The repository is private.
3. The repository variable `WEEKLY_RUN_ENABLED` is `true`.
4. The secrets `ANTHROPIC_API_KEY` and `WUSHILAND_WEBHOOK_URL` are set.

The workflow collects new videos before the report when the `APIFY_TOKEN` secret is set. You can also schedule it on your own machine, for example with cron: `0 9 * * 1 cd /path/to/repo && python3 -m wushiland.weekly`.

## Collecting videos

```sh
python -m wushiland.ingest.apify            # show the plan and estimated cost
python -m wushiland.ingest.apify --confirm  # collect (spends Apify credit)
python -m wushiland.weekly --collect        # collect, then write the report
```

This searches a few tea related terms on TikTok and Instagram through Apify and keeps videos from the last seven days. It needs `APIFY_TOKEN`. Each run has a charge limit, and a monthly limit (`WUSHILAND_APIFY_MONTHLY_CAP_USD`, default 5) is checked before a run starts. An unfinished run is resumed, not started again. Collected data stays in `runtime/`.

## Models and spending

| Setting | Default |
|---|---|
| `WUSHILAND_CLAUDE_MODEL` | `claude-sonnet-5-5` |
| `WUSHILAND_MONTHLY_CAP_USD` | `50` |

Each call is checked against the monthly cap before it is sent, and its estimated cost is recorded in `runtime/spend.json`. One agent run is also limited by model calls, tool calls, time and cost. If a limit is reached, the output falls back to templates and says so.

The cap covers model calls made from this copy of the app only. It does not cover data collection. Also set a spend limit in the provider account.

Requests use the provider's fallback option, so a declined request may be answered by an earlier Claude model.

## Agent tools

The tools are declared in `wushiland/tools.py`: calendar, weather, menu, trend evidence, creative references, event conflicts, posting window, brand and safety check, and brief submission. Each call and its stated reason appear under **Agent decisions**.

The agent's guidance is loaded from `skills/wushiland-brief/`. The brand voice file is a draft.

## Guardrails

`wushiland/guardrails.py` checks briefs, templates and trend ideas with keyword rules. Compare behaviour with the rules on and off:

```sh
python scripts/compare_guardrails.py
```

The comparison uses hand written drafts and calls no model. Keyword rules miss things, so staff review is required.

## Current limits

- Not yet run against the live Claude API. All tests use scripted replies.
- No chat interface.
- No daily trend alerts.
- The local app's online button still uses the older Bright Data collector. Apify collection runs from the command line or the weekly job.
- Weather is simulated. The calendar has few campus events and no sports or academic dates.
- No hosted version.
- No evaluation with human ratings.
- The model reads captions, dates and metrics. It does not watch videos.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests run offline and need no keys.

## More

- [START_HERE.md](START_HERE.md): data sources and uploads
- [PROJECT_SCOPE.md](PROJECT_SCOPE.md): project scope draft
