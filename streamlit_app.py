"""Staff web page: plan a week, review briefs, check trends and ask questions.

Run with: streamlit run streamlit_app.py
It needs APP_PASSWORD. It never collects data and never posts anything.
The look is in wushiland/ui.py and wushiland/ui.css. Photos are served from static/img.
"""
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st

from wushiland import budget, dashboard, guardrails, ui
from wushiland.agent import ET, generate, load
from wushiland.agent_loop import AgentPlanner
from wushiland.chat import ChatSession, latest_result, recent_drinks, recent_ideas
from wushiland.critic import score_briefs
from wushiland.language import label as video_label, translate
from wushiland import menu_store
from wushiland.llm import review_trends
from wushiland.reviews import FORMATS, add_review, load_reviews
from wushiland.snapshot import ROOT, saved_data
from wushiland.weekly import build_report

RUNTIME = Path(os.getenv("WUSHILAND_RUNTIME", str(ROOT / "runtime")))
LOGO = ROOT / "static" / "img" / "logo.png"


def setting(name, default=""):
    """Read a server secret first, then the environment."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except FileNotFoundError:
        pass
    return os.getenv(name, default)


def limit(name, default):
    """A daily limit from the settings. A value that is not a whole number keeps the default."""
    try:
        return max(0, int(setting(name, str(default))))
    except ValueError:
        return default


def spending():
    """Spent and cap this month, or the reason they cannot be read."""
    try:
        return budget.spent_this_month(), budget.monthly_cap(), None
    except budget.BudgetError as error:
        return 0.0, 0.0, str(error)


@st.cache_data(ttl=300, show_spinner=False)
def menu():
    products = load("products")
    return products, load("menu_options"), {product["name"]: product["category"] for product in products}


@st.cache_data(ttl=300, show_spinner=False)
def planned_recently(start, runtime):
    return set(recent_drinks(start, runtime))


st.set_page_config(page_title="Wushiland Boba video briefs", page_icon=str(LOGO), layout="wide",
                   initial_sidebar_state="collapsed")
st.html(ui.stylesheet())

password = setting("APP_PASSWORD")
if len(password) < 8:
    st.html(ui.locked())
    st.error("The page is locked. Set APP_PASSWORD (at least 8 characters) in the server secrets.")
    st.stop()
if not st.session_state.get("signed_in"):
    art, panel = st.columns([1.05, 1], gap="large", vertical_alignment="center")
    with art:
        st.html(ui.signin_art())
    with panel:
        st.html(ui.signin_heading())
        with st.form("sign_in", border=False):
            entered = st.text_input("Password", type="password", placeholder="Staff password")
            if st.form_submit_button("Sign in", type="primary", icon=":material/login:", width="stretch"):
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
        st.html(ui.signin_note())
    st.stop()

key = setting("ANTHROPIC_API_KEY")
if key:
    # One server key for everyone. Visitors cannot enter or see it.
    os.environ["ANTHROPIC_API_KEY"] = key
for name in ("WUSHILAND_MONTHLY_CAP_USD", "WUSHILAND_CLAUDE_MODEL"):
    if setting(name):
        os.environ[name] = setting(name)
RUN_LIMIT = limit("DAILY_RUN_LIMIT", 10)
CHAT_LIMIT = limit("DAILY_CHAT_LIMIT", 40)

if "result" not in st.session_state:
    st.session_state.result = latest_result(RUNTIME)
# A message saved before a rerun, shown once after it.
if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"), icon=":material/check_circle:")

result = st.session_state.result
has_key = bool(os.getenv("ANTHROPIC_API_KEY"))
spent, cap, spend_error = spending()
products, options, categories = menu()
now = datetime.now(ET)
approved = dashboard.approvals_for(RUNTIME, result) if result else []
done = {item["draft_id"] for item in approved}

with st.container(key="topbar"):
    brand, account = st.columns([5, 1], vertical_alignment="center")
    with brand:
        st.html(ui.top_bar())
    with account:
        with st.container(horizontal=True, horizontal_alignment="right"):
            if st.button("Sign out", icon=":material/logout:", type="tertiary"):
                for name in ("signed_in", "result", "chat", "history", "failures"):
                    st.session_state.pop(name, None)
                st.rerun()
st.html(ui.hero(result, len(approved), has_key))
st.html(ui.kpis(result, len(approved), dashboard.data_age_days(result) if result else None,
                spent, cap, spend_error, now))

plan_tab, trend_tab, menu_tab, alert_tab, chat_tab, how_tab = st.tabs([
    ":material/movie: Plan and approve", ":material/trending_up: Trends and video review",
    ":material/local_cafe: Menu", ":material/notifications: Alerts", ":material/forum: Ask",
    ":material/route: How it was made"])

with plan_tab:
    today = now.date()
    with st.expander("Plan a different week" if result else "Plan a week", expanded=not result,
                     icon=":material/edit_calendar:"):
        with st.form("plan", border=False):
            when, request = st.columns([1, 2.4])
            start = when.date_input("First day of the week",
                                    value=today - timedelta(days=today.weekday()) + timedelta(weeks=1))
            wish = request.text_area("Request for the agent (optional)", max_chars=600, height=96,
                                     placeholder="For example: one video about oat milk for tea lattes.",
                                     help="Sent to the model. Do not enter sales figures or private information.")
            left = dashboard.allowance_left(RUNTIME, "plans", RUN_LIMIT)
            st.caption(f"Planning takes a minute or two. {left} of {RUN_LIMIT} plans left today.")
            go = st.form_submit_button("Plan this week", type="primary", icon=":material/auto_awesome:")
        if go:
            if not dashboard.use_allowance(RUNTIME, "plans", RUN_LIMIT):
                st.error("Today's planning limit is reached.")
            else:
                try:
                    with st.spinner("The agent is working. This can take a minute or two."), \
                            dashboard.PLAN_LOCK, saved_data(RUNTIME):
                        planner = AgentPlanner(wish, recent_ideas=recent_ideas(start, RUNTIME),
                                               recent_drinks=recent_drinks(start, RUNTIME)) if has_key else None
                        fresh = generate(start, planner=planner,
                                         reviewer=review_trends if has_key else None,
                                         critic=score_briefs if has_key else None,
                                         translator=translate if has_key else None,
                                         live_weather=setting("WUSHILAND_LIVE_WEATHER") == "1")
                    dashboard.write_json(RUNTIME / "reports" / f"week-{start}.json", fresh)
                    st.session_state.result = fresh
                    st.session_state.pop("chat", None)
                    st.session_state.flash = f"Planned the week of {start:%B} {start.day}."
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

    if not result:
        st.html(ui.empty_state("No plan yet", "Choose a week above and select Plan this week. "
                                              "The agent drafts up to five briefs for staff to review."))
    else:
        if result["mode"] == "Templates":
            st.error("TEMPLATE FALLBACK. The AI agent did not produce these briefs.", icon=":material/warning:")
        elif result["mode"] == "Mixed":
            st.warning("Some briefs are templates, not AI drafts.", icon=":material/warning:")
        st.html(ui.section("Posting schedule", "The week at a glance",
                           "Suggested posting times, with the campus dates and holidays the agent was given."))
        st.html(ui.schedule(result, categories, today))

        heading, actions = st.columns([3, 2], vertical_alignment="bottom")
        with heading:
            st.html(ui.section("Drafts to review", "Ranked by fit",
                               "Edit anything, then approve it. Approved briefs go to headquarters in a file "
                               "you download and send yourself."))
        with actions:
            with st.container(horizontal=True, horizontal_alignment="right"):
                if approved:
                    st.download_button(f"Download {len(approved)} approved brief(s)",
                                       dashboard.submission_text(approved), file_name=f"approved-{result['start']}.txt",
                                       type="primary", icon=":material/send:", on_click="ignore")
                notes = [f"Model spend unavailable. {spend_error}"] if spend_error else []
                report = build_report(result, spent, cap, notes)
                st.download_button("Download the full weekly report", report, file_name=f"week-{result['start']}.md",
                                   icon=":material/description:", on_click="ignore")
        if not result["briefs"]:
            st.warning("No eligible posting date remains in this week.")
        for number, brief in enumerate(result["briefs"], 1):
            draft = dashboard.draft_id(brief)
            with st.container(border=True, key=f"brief-{number}"):
                st.html(ui.brief_card(number, brief, categories.get(brief["product"]), draft in done))
                with st.expander(ui.reasons_label(brief), icon=":material/fact_check:"):
                    st.html(ui.reasons(brief))
                    for source in dict.fromkeys(brief["sources"]):
                        if source.startswith("https://"):
                            st.link_button(source[:80], source, icon=":material/open_in_new:")
                with st.expander("Edit and approve again" if draft in done else "Edit and approve",
                                 icon=":material/task_alt:"):
                    with st.form(f"approve-{result['start']}-{draft}", border=False):
                        hook = st.text_input("Hook", brief["hook"])
                        concept = st.text_area("Concept", brief["concept"])
                        left_side, right_side = st.columns(2)
                        script = left_side.text_area("Script, three lines", "\n".join(brief["script"]), height=210)
                        shots = right_side.text_area("Shots, three lines", "\n".join(brief["shots"]), height=210)
                        reviewer = st.text_input("Your name")
                        if st.form_submit_button("Approve for headquarters", type="primary",
                                                 icon=":material/check:"):
                            edits = {"hook": hook, "concept": concept,
                                     "script": [line for line in script.splitlines() if line.strip()],
                                     "shots": [line for line in shots.splitlines() if line.strip()]}
                            try:
                                dashboard.approve(RUNTIME, result, brief, edits, reviewer)
                            except ValueError as error:
                                st.error(str(error))
                            else:
                                st.session_state.flash = f"Approved brief {number}. Download the approved file above."
                                st.rerun()

with trend_tab:
    reviews = (result or {}).get("trend_reviews", [])
    st.html(ui.trend_intro(reviews))
    if not reviews:
        st.info("No trend candidates in this plan. Collect videos first.")
    watched = load_reviews()
    for number, item in enumerate(reviews, 1):
        with st.container(border=True, key=f"topic-{number}"):
            st.html(ui.topic_card(number, item, categories))
            if item.get("language_note"):
                st.warning(item["language_note"], icon=":material/translate:")
            videos = item.get("evidence", [])
            if not videos:
                continue
            with st.expander(f"Watch and review {len(videos)} video{'s' if len(videos) != 1 else ''}",
                             icon=":material/play_circle:"):
                columns = st.columns(2)
                for index, video in enumerate(videos):
                    url = video["source_url"]
                    with columns[index % 2], st.container(border=True, key=f"video-{number}-{index}"):
                        st.html(ui.video_head(index, video, watched.get(url)))
                        st.text(video_label(video))
                        st.text("Caption: " + video.get("caption", "")[:300])
                        if video.get("translation"):
                            st.text("Caption translated by AI: " + video["translation"])
                        st.link_button(f"Watch video {index + 1}", url, icon=":material/open_in_new:",
                                       width="stretch")
                        with st.form(f"watch-{item['candidate_id']}-{index}", border=False):
                            seen = st.selectbox("Format you saw", FORMATS,
                                                format_func=lambda value: ui.FORMAT_NAMES.get(value, value))
                            name = st.text_input("Your name")
                            if st.form_submit_button("I watched this video", icon=":material/visibility:",
                                                     width="stretch"):
                                try:
                                    add_review(url, seen, name)
                                except ValueError as error:
                                    st.error(str(error))
                                else:
                                    st.session_state.flash = f"Saved: video {index + 1} reviewed as {seen}."
                                    st.rerun()

with menu_tab:
    st.html(ui.menu_banner(len(products)))
    present = {product["category"] for product in products}
    choices = ["All"] + [name for name in ui.CATEGORY_ORDER if name in present]
    chosen = st.pills("Category", choices, default="All", key="menu_category", label_visibility="collapsed")
    popular_only = st.toggle("Popular only (a crown on the menu)", key="menu_popular")
    planned = {brief["product"] for brief in result["briefs"]} if result else set()
    recent = planned_recently(result["start"], str(RUNTIME)) if result else set()
    cold = bool(result) and guardrails.is_cold(result["weather"])
    st.html(ui.menu_grid(products, chosen, popular_only, planned, recent, cold))
    st.html(ui.ordering(options))

    with st.expander("Add or remove a drink"):
        st.caption("Use this when the menu changes. Plans and the topic check use the new list.")
        with st.form("add_drink", clear_on_submit=True):
            new_name = st.text_input("Drink name")
            new_category = st.selectbox("Category", [name for name in ui.CATEGORY_ORDER if name in present])
            new_hot = st.checkbox("Can be served hot (red cup icon on the menu)")
            new_popular = st.checkbox("Popular (crown on the menu)")
            add_clicked = st.form_submit_button("Add drink")
        remove_name = st.selectbox("Remove a drink", [""] + sorted(item["name"] for item in products))
        remove_ok = st.checkbox("Yes, remove this drink from the menu", key="remove_ok")
        remove_clicked = st.button("Remove drink")
        edit = None
        try:
            if add_clicked:
                edit = (menu_store.add_drink(products, new_name, new_category, new_hot, new_popular),
                        f"Added {' '.join(new_name.split())}.")
            elif remove_clicked and remove_name and remove_ok:
                edit = (menu_store.delete_drink(products, remove_name), f"Removed {remove_name}.")
            elif remove_clicked:
                st.warning("Choose a drink and tick the box to confirm.")
        except menu_store.MenuError as error:
            st.error(str(error))
        if edit:
            menu_store.save_local(edit[0])
            token = setting("GITHUB_MENU_TOKEN")
            try:
                if not token:
                    raise menu_store.MenuError("No GitHub token is set.")
                menu_store.save_github(edit[0], token, setting("GITHUB_MENU_REPO", menu_store.DEFAULT_REPO),
                                       setting("GITHUB_MENU_BRANCH", "main"))
                note = "Saved to GitHub, so it stays after a restart."
            except menu_store.MenuError as error:
                note = f"Saved on this page only and lost on restart ({error})"
            menu.clear()
            st.session_state.flash = f"{edit[1]} {note}"
            st.rerun()

with alert_tab:
    # The scheduled check saves alerts to the shared folder on the hosted page.
    local = RUNTIME / "alerts.json"
    state = dashboard.read_json(local if local.exists() else ROOT / "shared" / "alerts.json", {})
    last = state.get("last_run")
    alerts = state.get("alerts", [])
    st.html(ui.section("Topics several creators are posting", "Daily check",
                       "Each alert is a lead to check, not a verified trend. Watch the videos before using an idea."))
    if not last:
        st.info("The daily check has not run here yet.")
    else:
        st.html(ui.alerts_status(last, len(alerts)))
        if last.get("warming_up"):
            st.warning("Warming up. Alerts start after one week of history.")
    if last and not alerts:
        st.html(ui.empty_state("No alerts yet", "New topics appear here after the daily check finds them.", "info"))
    for number, alert in enumerate(reversed(alerts), 1):
        with st.container(border=True, key=f"alert-{number}"):
            st.html(ui.alert_card(alert))
            if alert.get("language_note"):
                st.warning(alert["language_note"], icon=":material/translate:")
            for text in alert.get("translations", []):
                st.text("Caption translated by AI: " + text)
            with st.container(horizontal=True):
                for index, link in enumerate(alert.get("links", []), 1):
                    st.link_button(f"{ui.platform(link)} video {index}", link, icon=":material/open_in_new:")

with chat_tab:
    if not result:
        st.html(ui.empty_state("Plan a week first", "The assistant answers questions about a saved plan.", "info"))
    elif not has_key:
        st.html(ui.empty_state("Chat needs a model key", "Ask an administrator to add the model key to the "
                                                         "server secrets.", "lock"))
    else:
        if "chat" not in st.session_state:
            st.session_state.chat = ChatSession(result)
            st.session_state.history = []
        st.html(ui.chat_intro(result, dashboard.allowance_left(RUNTIME, "chats", CHAT_LIMIT), CHAT_LIMIT))
        for role, text in st.session_state.history:
            with st.chat_message(role, avatar=str(LOGO) if role == "assistant" else ":material/person:"):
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
    st.html(ui.pipeline())
    st.html(ui.trace((result or {}).get("trace", [])))

st.html(ui.footer())
