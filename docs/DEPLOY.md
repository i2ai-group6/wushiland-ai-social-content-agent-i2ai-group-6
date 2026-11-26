# Deployment and scheduling

## Staff page on Streamlit Community Cloud

1. Push the code to a private repository you control.
2. In Streamlit Community Cloud create an app from that repository, main file `streamlit_app.py`.
3. Under the app's secrets add:

```toml
APP_PASSWORD = "a long password"
ANTHROPIC_API_KEY = ""
WUSHILAND_MONTHLY_CAP_USD = "15"
DAILY_RUN_LIMIT = "10"
DAILY_CHAT_LIMIT = "40"
WUSHILAND_LIVE_WEATHER = "1"
```

4. Open the app, sign in and plan a week.

The hosted page never collects data itself. It reads the newest data that the scheduled jobs save in `shared/`. Files written by the page (approvals, video reviews) can be lost when it restarts, so download approvals.

Never commit `.streamlit/secrets.toml` or `.env`.

## Automatic data on GitHub Actions

Both jobs stay off unless the repository is private. The daily job collects videos, checks for new topics and saves the results to `shared/`. The Monday job plans the week from that data, saves the report to `shared/` and sends it to the webhook. The hosted page should update after each saved change.

Merge to the default branch, then set:

| Kind | Name |
|---|---|
| Secret | `ANTHROPIC_API_KEY`, `APIFY_TOKEN`; optional `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, or `WUSHILAND_WEBHOOK_URL` |
| Variable | `DAILY_CHECK_ENABLED=true`, `WEEKLY_RUN_ENABLED=true` |
| Optional variable | `WUSHILAND_MONTHLY_CAP_USD` (default 15), `WUSHILAND_APIFY_MONTHLY_CAP_USD` (default 5) |

Under Settings, Actions, General, allow workflows read and write permissions. Run each job once by hand from the Actions tab, daily first. These jobs have not yet been run on GitHub.

A daily collection is estimated at about $0.25, so a $5 monthly cap covers about 20 days. `shared/` holds collected captions, creator names and counts. Never make a repository public after the jobs have run, because the history keeps that data.

## Telegram delivery

1. In Telegram, message `@BotFather`, send `/newbot` and follow the steps. Copy the token.
2. Create a group for the reports, add the bot, and send a message in the group.
3. Open `https://api.telegram.org/bot<token>/getUpdates` in your own browser and copy the group's chat id.
4. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Treat the token like a password.

Delivery has been tested with scripted replies only.

## On your own computer

```
0 9 * * 1 cd /path/to/repo && set -a && . ./.env && set +a && python3 -m wushiland.weekly --collect
```

## Apify token

A token with restricted access can stop the TikTok tool with "insufficient permissions", because it creates its own storage. In Apify, edit the token: allow creating storages, or set the Actor permission mode to full access for a token used only here.
