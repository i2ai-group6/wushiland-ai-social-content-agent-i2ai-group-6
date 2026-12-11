# Deployment and scheduling

## Staff page on Streamlit Community Cloud

1. Push the code to a private repository you control.
2. In Streamlit Community Cloud create an app from that repository. Choose the `main` branch, main file `streamlit_app.py`.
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

### Editing the menu from the page

The Menu tab lets staff add and remove drinks. To keep those changes after a restart, and so the Monday job uses them, the page commits `wushiland/data/products.json` to GitHub. Create a fine-grained token for this one repository with only **Contents: read and write**, and add it to the app secrets:

```toml
GITHUB_MENU_TOKEN = "the token"
GITHUB_MENU_REPO = "owner/repository"   # optional, defaults to the team repository
GITHUB_MENU_BRANCH = "main"             # optional
```

Without the token the change is saved on the page only and the page says it will be lost on restart. A saved change makes Streamlit redeploy the app within a minute or two. Treat the token like a password. Staff-added drinks are labelled as not yet reviewed in the file.

The hosted page never collects data itself. It reads the newest data that the scheduled jobs save in `shared/`. Files written by the page (approvals, video reviews) can be lost when it restarts, so download approvals.

Commit `.streamlit/config.toml` and `static/`: the page's theme and pictures come from them. Never commit `.streamlit/secrets.toml` or `.env`.

## Automatic data on GitHub Actions

Both jobs stay off unless the repository is private. The daily job (Tuesday to Sunday, 14:00 UTC) collects videos, checks for new topics and saves the results to `shared/`. The Monday job (13:00 UTC) collects, plans the week, checks for new topics, saves to `shared/` and sends results by email or the other channels you set. The email holds the schedule, scripts, shots and topic links; reasons, scores and sources stay in the app and the saved report. Scheduled Monday runs replace any earlier report for that week. A manual run does so only with the force box ticked. The hosted page should update after each saved change.

GitHub runs these jobs only when the workflow files are on the default branch, so merge first or change the default branch. Then set:

| Kind | Name |
|---|---|
| Secret | `ANTHROPIC_API_KEY`, `APIFY_TOKEN`; `WUSHILAND_EMAIL_FROM`, `WUSHILAND_EMAIL_PASSWORD`, `WUSHILAND_EMAIL_TO`; optional `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, or `WUSHILAND_WEBHOOK_URL` |
| Variable | `DAILY_CHECK_ENABLED=true`, `WEEKLY_RUN_ENABLED=true` |
| Optional variable | `WUSHILAND_MONTHLY_CAP_USD` (default 15), `WUSHILAND_APIFY_MONTHLY_CAP_USD` (default 5) |

The workflows request write permission themselves. Run each job once by hand from the Actions tab.

Estimated collection cost is about $0.34 a day and $0.49 on Mondays with searches run from the US, so a $5 monthly cap covers about two weeks. A full month needs a paid collection plan and a higher `WUSHILAND_APIFY_MONTHLY_CAP_USD`. Each copy of the app (scheduled jobs, hosted page, a laptop) keeps its own model spending record, so set their caps to add up to no more than the approved budget. `shared/` holds collected captions, creator names and counts. Never make a repository public after the jobs have run, because the history keeps that data.

## Email delivery

The business asked for reports by email. Use a separate account for the app, not a personal one.

1. Create a Gmail account for the app and turn on 2-Step Verification.
2. In the account's security settings create an app password.
3. Set these three values in `.env`, and later as repository secrets:

```
WUSHILAND_EMAIL_FROM=the new address
WUSHILAND_EMAIL_PASSWORD=the app password
WUSHILAND_EMAIL_TO=recipient addresses, separated by commas
```

Test with your own address as the only recipient first. `WUSHILAND_SMTP_HOST` changes the server (default `smtp.gmail.com`, SSL on port 465). Delivery from the scheduled job was confirmed on November 27, 2026.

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
