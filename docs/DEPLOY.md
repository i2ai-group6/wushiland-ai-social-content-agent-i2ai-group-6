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

The hosted page never collects data. It uses the data in the repository, so it has no fresh trends. Files it writes can be lost when the app restarts. Download approvals and reports.

Never commit `.streamlit/secrets.toml` or `.env`.

## Monday report and daily check on GitHub Actions

Both workflows stay off unless the repository is private. Merge to the default branch, then set:

| Kind | Name |
|---|---|
| Secret | `ANTHROPIC_API_KEY`, `APIFY_TOKEN`, `WUSHILAND_WEBHOOK_URL` |
| Variable | `WEEKLY_RUN_ENABLED=true`, `DAILY_CHECK_ENABLED=true` |
| Optional variable | `WUSHILAND_MONTHLY_CAP_USD`, `WUSHILAND_APIFY_MONTHLY_CAP_USD` |

Run each once by hand from the Actions tab. A daily collection uses up to about $0.35, so a $5 monthly cap covers about two weeks. Raise the cap only with a paid plan and a limit in the Apify account.

## On your own computer

```
0 9 * * 1 cd /path/to/repo && set -a && . ./.env && set +a && python3 -m wushiland.weekly --collect
```

## Apify token

A token with restricted access can stop the TikTok tool with "insufficient permissions", because it creates its own storage. In Apify, edit the token: allow creating storages, or set the Actor permission mode to full access for a token used only here.
