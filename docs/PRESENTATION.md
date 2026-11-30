# Presentation plan

## Slide outline

1. Problem: little time to follow trends and plan content, hardest in slow periods
2. Approach: an agent that proposes, code that checks, people who decide
3. Architecture diagram (README)
4. Research: AgentDojo on prompt injection, τ-bench on tool agent reliability, and what we did about each
5. Code demo: `python scripts/demo_agent.py` shows the tool loop in `wushiland/agent_loop.py` (the model chooses tools, results return, limits stop it)
6. Live demo
7. Guardrails with and without
8. Evaluation results and what is not measured
9. Business opportunity and challenges: low running cost, but data access, platform terms, brand fit and staff time
10. Responsible AI
11. What's next
12. Team and collaboration

Cite AI tool use on the slides and poster, as the course policy asks.

Do not show client business data such as costs or sales. The business allows its name, "Wushiland Boba". Ask before showing anything doubtful.

## Demo script, about four minutes

1. Open the staff page and sign in.
2. Show a saved plan: reasons, sources, posting times, the blocked game day.
3. Edit a brief to say "half price". Approval is refused. Fix it and approve.
4. Trends tab: open a topic, show that adoption needs three watched videos.
5. Ask tab: "Why this posting date?"
6. How it was made tab: the tool calls and their reasons.
7. Terminal: `python scripts/compare_guardrails.py`.

## Backup if the network or model fails

- Generate a good plan the day before and keep `runtime/` on the demo laptop.
- Record a screen capture of the full demo.
- If the code demo cannot reach the model, run `python scripts/demo_agent.py --replay` and say it is a saved run.
- If showing simulated data, say so aloud. It is labelled on screen.

## One concept for a general audience

A normal program follows fixed steps. Our agent is given a goal and a set of tools, and it chooses which to use. We keep the rules that matter in ordinary code, so the agent can suggest but cannot break them or publish anything.
