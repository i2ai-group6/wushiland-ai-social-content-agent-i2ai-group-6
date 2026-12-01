"""Staff web page: plan a week, review briefs, check trends and ask questions.

Run with: streamlit run streamlit_app.py
It needs APP_PASSWORD. It never collects data and never posts anything.
"""
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st

from wushiland import budget, dashboard
from wushiland.agent import ET, generate
from wushiland.agent_loop import AgentPlanner
from wushiland.chat import ChatSession, latest_result, recent_drinks, recent_ideas
from wushiland.critic import score_briefs
from wushiland.language import counts as video_counts, label as video_label, translate
from wushiland.llm import review_trends
from wushiland.reviews import FORMATS, add_review, load_reviews
from wushiland.snapshot import ROOT, saved_data
from wushiland.trend_review import drink_idea
from wushiland.weekly import build_report

RUNTIME = Path(os.getenv("WUSHILAND_RUNTIME", str(ROOT / "runtime")))


def setting(name, default=""):
    """Read a server secret first, then the environment."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except FileNotFoundError:
        pass
    return os.getenv(name, default)


st.set_page_config(page_title="Wushiland Boba video briefs", page_icon="🍵", layout="wide")
st.title("Wushiland Boba: weekly video briefs")

password = setting("APP_PASSWORD")
if len(password) < 8:
    st.error("The page is locked. Set APP_PASSWORD (at least 8 characters) in the server secrets.")
    st.stop()
if not st.session_state.get("signed_in"):
    with st.form("sign_in"):
        entered = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in"):
            if st.session_state.get("failures", 0) >= 5:
                st.error("Too many attempts. Close this tab and try later.")
            elif dashboard.password_matches(entered, password):
                st.session_state.signed_in = True
                st.rerun()
            else:
                st.session_state.failures = st.session_state.get("failures", 0) + 1
                # Slow down repeated guessing.
                time.sleep(2)
                st.error("Wrong password.")
    st.stop()

key = setting("ANTHROPIC_API_KEY")
if key:
    # One server key for everyone. Visitors cannot enter or see it.
    os.environ["ANTHROPIC_API_KEY"] = key
for name in ("WUSHILAND_MONTHLY_CAP_USD", "WUSHILAND_CLAUDE_MODEL"):
    if setting(name):
        os.environ[name] = setting(name)
RUN_LIMIT = int(setting("DAILY_RUN_LIMIT", "10"))
CHAT_LIMIT = int(setting("DAILY_CHAT_LIMIT", "40"))

if "result" not in st.session_state:
    st.session_state.result = latest_result(RUNTIME)

with st.sidebar:
    st.header("Status")
    if not os.getenv("ANTHROPIC_API_KEY"):
        st.warning("No model key. Plans will be templates.")
    try:
        st.metric("Model spend this month", f"${budget.spent_this_month():.2f} of ${budget.monthly_cap():.0f}")
    except budget.BudgetError as error:
        st.error(str(error))
    current = st.session_state.result
    if current:
        age = dashboard.data_age_days(current)
        if age is None:
            st.warning("No trend data was available.")
        elif age > 7:
            st.warning(f"Trend data is {age} days old.")
        else:
            st.success(f"Trend data is {age} days old.")
    st.caption("Staff review everything. Nothing is posted automatically.")

plan_tab, trend_tab, alert_tab, chat_tab, how_tab = st.tabs(
    ["Plan and approve", "Trends and video review", "Alerts", "Ask", "How it was made"])

with plan_tab:
    today = datetime.now(ET).date()
    with st.form("plan"):
        start = st.date_input("First day of the week", value=today - timedelta(days=today.weekday()) + timedelta(weeks=1))
        wish = st.text_area("Request for the agent (optional)", max_chars=600,
                            help="Sent to the model. Do not enter sales figures or private information.")
        go = st.form_submit_button("Plan this week", type="primary")
    if go:
        if not dashboard.use_allowance(RUNTIME, "plans", RUN_LIMIT):
            st.error("Today's planning limit is reached.")
        else:
            try:
                with st.spinner("The agent is working. This can take a minute or two."), dashboard.PLAN_LOCK, saved_data(RUNTIME):
                    has_key = bool(os.getenv("ANTHROPIC_API_KEY"))
                    planner = AgentPlanner(wish, recent_ideas=recent_ideas(start, RUNTIME),
                                           recent_drinks=recent_drinks(start, RUNTIME)) if has_key else None
                    result = generate(start, planner=planner,
                                      reviewer=review_trends if has_key else None,
                                      critic=score_briefs if has_key else None, translator=translate if has_key else None,
                                      live_weather=setting("WUSHILAND_LIVE_WEATHER") == "1")
                dashboard.write_json(RUNTIME / "reports" / f"week-{start}.json", result)
                st.session_state.result = result
                st.session_state.pop("chat", None)
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    result = st.session_state.result
    if not result:
        st.info("No plan yet. Choose a week and select Plan this week.")
    else:
        st.subheader(f"{result['start']} to {result['end']}")
        if result["mode"] == "Templates":
            st.error("TEMPLATE FALLBACK. The AI agent did not produce these briefs.")
        elif result["mode"] == "Mixed":
            st.warning("Some briefs are templates, not AI drafts.")
        weather = result["weather"]
        st.caption(f"{weather.get('label', 'SIMULATED')} weather: {weather['condition']}, {weather['fahrenheit']}F. "
                   f"Audience: {weather['audience']}. Drafting mode: {result['mode']}.")
        events = [f"{e['name']} ({'no posting' if e.get('kind') == 'avoid' else e['start']})" for e in result["events"]]
        st.text("Calendar: " + (", ".join(events) or "no listed events"))
        if not result["briefs"]:
            st.warning("No eligible posting date remains in this week.")
        done = {item["draft_id"] for item in dashboard.approvals_for(RUNTIME, result)}
        for number, brief in enumerate(result["briefs"], 1):
            label = f"{number}. {brief['product']}, {brief['posting_time'][:10]}"
            label += f", brand fit {brief['brand_score']}/5" if "brand_score" in brief else ", not brand scored"
            with st.expander(label + (" (approved)" if dashboard.draft_id(brief) in done else ""), expanded=number == 1):
                st.text(brief["hook"])
                with st.form(f"approve-{result['start']}-{dashboard.draft_id(brief)}"):
                    hook = st.text_input("Hook", brief["hook"])
                    concept = st.text_area("Concept", brief["concept"])
                    script = st.text_area("Script, three lines", "\n".join(brief["script"]), height=170)
                    shots = st.text_area("Shots, three lines", "\n".join(brief["shots"]), height=170)
                    reviewer = st.text_input("Your name")
                    if st.form_submit_button("Approve for headquarters"):
                        edits = {"hook": hook, "concept": concept,
                                 "script": [line for line in script.splitlines() if line.strip()],
                                 "shots": [line for line in shots.splitlines() if line.strip()]}
                        try:
                            dashboard.approve(RUNTIME, result, brief, edits, reviewer)
                            st.success("Approved. Download the submission below.")
                        except ValueError as error:
                            st.error(str(error))
                st.text("Why:\n" + "\n".join("- " + line for line in brief["rationale"]))
                for source in dict.fromkeys(brief["sources"]):
                    if source.startswith("https://"):
                        st.link_button(source[:80], source)
                st.caption(brief["staff_review"])
        records = dashboard.approvals_for(RUNTIME, result)
        if records:
            st.download_button(f"Download {len(records)} approved brief(s)", dashboard.submission_text(records),
                               file_name=f"approved-{result['start']}.txt")
        report = build_report(result, budget.spent_this_month(), budget.monthly_cap())
        st.download_button("Download the full weekly report", report, file_name=f"week-{result['start']}.md")

with trend_tab:
    st.write("A small sample, not a trending chart. A trend can be adopted only after staff record "
             "the same format in three of its videos, then plan the week again.")
    reviews = (st.session_state.result or {}).get("trend_reviews", [])
    if not reviews:
        st.info("No trend candidates in this plan. Collect videos first.")
    watched = load_reviews()
    for item in reviews:
        with st.expander(f"{item['label']}: {item['decision']}"):
            if item.get("language_note"):
                st.warning(item["language_note"])
            st.text(item["reason"])
            if drink_idea(item):
                draft = item["creative_draft"]
                st.text(drink_idea(item) + "\nHook: " + draft["hook"] + "\n"
                        + "\n".join("- " + s for s in draft["shots"]))
            for index, video in enumerate(item["evidence"]):
                url = video["source_url"]
                st.link_button(f"Watch video {index + 1}", url)
                st.text(f"{video_counts(video)} Posted: {video['published_at'][:10]}."
                        + (f" Reviewed as {watched[url]['format']}." if url in watched else ""))
                st.text(video_label(video) + "\nCaption: " + video.get("caption", "")[:300])
                if video.get("translation"):
                    st.text("Caption translated by AI: " + video["translation"])
                with st.form(f"watch-{item['candidate_id']}-{index}"):
                    seen = st.selectbox("Format you saw", FORMATS)
                    name = st.text_input("Your name")
                    if st.form_submit_button("I watched this video"):
                        try:
                            add_review(url, seen, name)
                            st.success("Saved.")
                        except ValueError as error:
                            st.error(str(error))

with alert_tab:
    # The scheduled check saves alerts to the shared folder on the hosted page.
    local = RUNTIME / "alerts.json"
    state = dashboard.read_json(local if local.exists() else ROOT / "shared" / "alerts.json", {})
    last = state.get("last_run")
    if not last:
        st.info("The daily check has not run here yet.")
    else:
        st.write(f"Last check: {last['date']}. Qualifying topics: {last['qualifying']}.")
        if last["warming_up"]:
            st.warning("Warming up. Alerts start after one week of history.")
    for alert in reversed(state.get("alerts", [])):
        st.subheader(alert["date"])
        if alert.get("language_note"):
            st.warning(alert["language_note"])
        st.text(f"{alert['label']}\n{alert['reason']}\nUnreviewed idea: {alert['idea']}")
        for text in alert.get("translations", []):
            st.text("Caption translated by AI: " + text)
        for link in alert["links"]:
            st.link_button(link[:80], link)

with chat_tab:
    if not st.session_state.result:
        st.info("Plan a week first.")
    elif not os.getenv("ANTHROPIC_API_KEY"):
        st.info("Chat needs a model key.")
    else:
        if "chat" not in st.session_state:
            st.session_state.chat = ChatSession(st.session_state.result)
            st.session_state.history = []
        for role, text in st.session_state.history:
            with st.chat_message(role):
                st.text(text)
        question = st.chat_input("Ask about this week's plan")
        if question:
            if not dashboard.use_allowance(RUNTIME, "chats", CHAT_LIMIT):
                st.error("Today's chat limit is reached.")
            else:
                try:
                    with st.spinner("Thinking"):
                        reply = st.session_state.chat.ask(question)
                    note = "Checked: " + ", ".join(dict.fromkeys(reply["tools_used"])) if reply["tools_used"] else ""
                    if reply["warnings"]:
                        note += "\nReview before using: " + " ".join(reply["warnings"])
                    st.session_state.history += [("user", question), ("assistant", reply["answer"] + "\n\n" + note)]
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

with how_tab:
    st.write("Every step the application and the agent took for this plan.")
    for step in (st.session_state.result or {}).get("trace", []):
        st.text(step)
