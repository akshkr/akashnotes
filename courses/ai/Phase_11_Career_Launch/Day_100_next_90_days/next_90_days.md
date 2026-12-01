# Launch: Your Next 90 Days

After Day 100, no syllabus picks your next task, and the tools keep moving. OpenAI's Evals platform shut
down on 2026-11-30, and `gpt-4o` follows on 2027-01-14. Pick one direction and plan 13 weeks of outputs you
ship, so the learning keeps going as work someone can see.

## The big picture

```mermaid
flowchart TD
    A["Final audit: D1, D63, D100"] -->|"strengths and gaps"| S["One specialization"]
    P["Postings you'd apply to"] --> S
    S -->|"one output a week"| N["90-day plan"]
    J["Job-search plan"] -->|"runs alongside"| N
    N --> F["Friday review: changelogs, one log line"]
    F -->|"day 30 and 60: keep or switch"| S
    F -->|"day 90"| A
```

A **specialization** is the one area you go deep in for the next 90 days, while the rest stays at working
level. A **weekly output** is something public you ship that week, with a number in it: a README table, a
post, a merged pull request. The audit says where you're strong, the postings say what's wanted, and the
Friday review keeps the plan honest.

> **Coming from Software Engineering?** It's a quarterly roadmap for yourself: one theme, a demo every week,
> and a go or no-go call at each milestone.

## How it works

### 1. Score the final audit

Open `skills_audit.md` and fill in its D100 column: same 20 skills, same 0–5 scale. The honesty test for
every 4 or 5: could you build it from a blank file today, without notes? Day 1's sample learner, continuing
from [Day 63](../../Phase_6_Agents/Day_063_career_checkpoint/career_checkpoint.md):

| Group (items) | D1 | D63 | D100 | Max | What moved it since Day 63 |
|---|---|---|---|---|---|
| APIs & prompting (1–3) | 5 | 11 | 13 | 15 | Cost at scale and routing ([D85](../../Phase_9_Production/Day_085_caching_cost_scale/caching_cost_scale.md)); open models ([D91](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md)–[D96](../../Phase_10_Open_Models_and_Fine_Tuning/Day_096_evaluating_distilling_small_models/evaluating_distilling_small_models.md)) |
| Structured output (4–5) | 2 | 7 | 8 | 10 | Typed UI components checked against a registry ([D80](../../Phase_9_Production/Day_080_generative_ui/generative_ui.md)) |
| Retrieval (6–8) | 2 | 10 | 11 | 15 | Embedding migration with no downtime ([D88](../../Phase_9_Production/Day_088_operating_ai_systems/operating_ai_systems.md)) |
| Tools & MCP (9–10) | 1 | 6 | 8 | 10 | Agents as tools ([D65](../../Phase_7_Multi_Agent_Systems/Day_065_handoffs_agents_as_tools/handoffs_agents_as_tools.md)); securing MCP ([D74](../../Phase_8_Safety_and_Security/Day_074_least_privilege_mcp_security/least_privilege_mcp_security.md)) |
| Evals & observability (11–13) | 2 | 10 | 12 | 15 | Online evals ([D86](../../Phase_9_Production/Day_086_monitoring_feedback/monitoring_feedback.md)); eval-gated releases ([D87](../../Phase_9_Production/Day_087_shipping_changes_safely/shipping_changes_safely.md)) |
| Agents (14–16) | 3 | 9 | 11 | 15 | Budgets across agents ([D67](../../Phase_7_Multi_Agent_Systems/Day_067_debate_multi_agent_ops/debate_multi_agent_ops.md)); act once, after approval (R4, [D76](../../Phase_8_Safety_and_Security/Day_076_capstone_r4_triage/capstone_r4_triage.md)) |
| Safety (17–18) | 2 | 3 | 7 | 10 | All of Phase 8, from threat models ([D68](../../Phase_8_Safety_and_Security/Day_068_threat_modeling/threat_modeling.md)) to red-team CI ([D75](../../Phase_8_Safety_and_Security/Day_075_red_teaming_ci/red_teaming_ci.md)) |
| Production & ops (19–20) | 7 | 7 | 9 | 10 | All of Phase 9, up to R5's launch ([D90](../../Phase_9_Production/Day_090_capstone_r5_launch/capstone_r5_launch.md)) |
| **Total** | **24** | **63** | **79** | **100** | |

79 is in the top band (66–100): you build and debug on your own. Read the groups, not only the total.
Retrieval gained 1 point because Phases 7–11 barely touch it. The top 3 gaps, by share of each group's
maximum, are now Safety (70%), then Retrieval and Agents (73% each).

### 2. Pick one specialization

Choose with three inputs. Your audit shows which groups are cheaper to deepen, and Day 63's requirement map
shows what the postings you'd apply to want. The third is the days you lost track of time on. Each path
starts where the course stopped.

| Path | Built here | Learn next | A first output on Atlas |
|---|---|---|---|
| Agents | D48–D67 | Long tasks that plan past [D51](../../Phase_6_Agents/Day_051_planning_replanning/planning_replanning.md)'s plan-and-replan | R3 on multi-issue cases; pass rate on a new, larger set |
| Search & retrieval | D23–D34, D88 | How vector indexes work inside; training a reranker | A reranker tuned on Orbit data; recall@5 before and after |
| Evals & AI quality | D42–D47, D86–D87 | Labelling workflows; eval tooling shared by teams | A per-release eval report; judge–human agreement each time |
| Infra & platform | D77–D90, D93 | Kubernetes; serving one model across several GPUs | An LLM gateway ([D84](../../Phase_9_Production/Day_084_reliability_fallbacks/reliability_fallbacks.md)) in front of R5; p95 and $ per request |
| Model customisation | D91–D96 | Preference tuning: training on better-or-worse answer pairs | A distilled triage model against R4's; accuracy and $ per 1k issues |

A weak group doesn't decide the path. Close it with one output inside the plan, or accept it and go deep
elsewhere.

> **Watch out:** a new framework will launch mid-plan and look like a better bet. Re-decide the path only at
> the day-30 and day-60 reviews, on evidence (replies, interview questions), never on a launch post.

### 3. Stay current with one habit

Read a few sources, in this order:

1. **Deprecations:** [OpenAI's deprecations page](https://developers.openai.com/api/docs/deprecations) lists
   each model's shutdown date and replacement.
2. **Changelogs** of what you pin: the [openai-python changelog](https://github.com/openai/openai-python/blob/main/CHANGELOG.md),
   the [MCP spec changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog), and one for
   each package in your lock file.
3. **Two or three practitioners** who test a claim before they post it. Stop there.

The habit is one Friday half-hour: skim those pages, and if something you pin changed, run your Atlas evals
on it before upgrading, as in [Day 87](../../Phase_9_Production/Day_087_shipping_changes_safely/shipping_changes_safely.md).
Then write one line in `log.md`. Patterns like retrieval, tool calls, the agent loop and evals outlast SDK
changes; the habit makes tool changes arrive as calendar items, not outages.

### 4. Run the job-search plan

Day 63's four weekly lanes carry on: build (your weekly output), learn (your path's next topic), apply and,
for freshers, DSA. The apply lane's first month:

| Week | Focus | What you do |
|---|---|---|
| 1 | Publish | Tag the release, finish the numbers-first README ([Day 99](../Day_099_portfolio/portfolio.md)), pin the repo |
| 2 | Warm outreach | Ask 5 people for a short chat about their team's work, not for a job |
| 3 | Apply | 3–5 tailored applications; lead each note with one release number |
| 4 | Interview | Drill [Day 97](../Day_097_system_design_interviews/system_design_interviews.md)'s design round and [Day 98](../Day_098_practical_interviews/practical_interviews.md)'s practical round; keep applying |

Track every application in one sheet, then read it as a funnel each Friday:

```mermaid
flowchart TD
    A["Applications"] --> R["Replies"] --> S["Screens"] --> O["Onsites"] --> F["Offers"]
    R -.->|"few replies"| X["Fix bullets, README, targeting"]
    S -.->|"screens fail"| Y["Day 98 drills"]
    O -.->|"onsites fail"| Z["Day 97 and 98 drills"]
```

The stage where it leaks names the fix. If you're switching roles, ask about AI work inside your company
first: your employer already trusts your engineering. If it's your first role, turn chats into referrals and
keep the daily DSA habit from Day 98.

## One example

Day 1's sample learner is a backend engineer. Production & ops is their strongest group (9 of 10), and the postings
they mapped on Day 63 ask for deploy and cost, so they pick Infra & platform. Safety, their weakest, gets one output in week 7. Their plan:

```text
# Next 90 days: Infra & platform. Switching roles. 6 hours a week.

Weeks 1-4: a gateway in front of R5
  W1   Tag Atlas v1.0; tour README with every number   | publish
  W2   Gateway: all of R5's model calls, one log line  | 5 chat asks
  W3   Per-tenant $ per request, read from the gateway | 3 applications
  W4   Post: "What one Atlas answer costs, and why"    | 3 apps, D97 drill
  Review: did a reader or interviewer ask about the post?

Weeks 5-8: prove it under load
  W5   Day 90's load test through the gateway: p95     | 3 apps
  W6   Fallback route; outage drill, time to recover   | 3 apps, D98 drill
  W7   Gap fix: Day 75's red-team suite via gateway    | 3 apps
  W8   Write-up: gateway numbers before and after      | follow-ups
  Review: which output came up in interviews?

Weeks 9-13: one step past the course
  W9   Atlas API on a local Kubernetes cluster         | 3 apps
  W10  Same load test on the cluster: p95 compared     | 3 apps
  W11  Autoscaling on; load test again                 | 3 apps
  W12  Write-up: running Atlas on Kubernetes           | follow-ups
  W13  Re-score the audit; write the next 90 days
```

Every week ships something public, and every build line has a number or a post someone can read. The two
reviews are where the path gets kept or switched.

## Quick check

```toy quiz
{"questions": [
  {"q": "On a final skills audit (0–5 per skill), your total rose 16 points since the last audit, but one group rose only 1. What's the most useful reading?",
   "options": ["The audit is broken: every group should rise", "Your later study barely touched that group: close it with one output, or go deep elsewhere", "Make that group your specialization, since it's your weakest"],
   "answer": 1, "why": "A total hides where study didn't reach. A flat group is a choice to make on purpose: a small fix inside the plan, or accept it and specialize where you're strong."},
  {"q": "Week 8 of a 90-day learning plan says: learn Kubernetes. What's the better entry?",
   "options": ["Watch a Kubernetes course", "Learn Kubernetes and Terraform together, to save time", "Run your app on a local cluster and publish its p95 latency in the README"],
   "answer": 2, "why": "A weekly output is public and has a number in it. 'Learn X' has no finish line and nothing a hiring manager can see."},
  {"q": "After 20 job applications you have 1 reply and no screens. Where is the leak most likely?",
   "options": ["Before anyone talks to you: resume bullets, README or targeting", "Coding-interview skills", "Salary expectations"],
   "answer": 0, "why": "The stage that leaks names the fix. With almost no replies, nobody has tested your interview skills yet; what they saw is the resume, the README and whether the role fits."}
]}
```

<details><summary>Go deeper: how 90-day plans fail</summary>

| Failure | What it looks like | The counter |
|---|---|---|
| Tool-chasing | A new framework each week, nothing finished | Tools enter only through the Friday review |
| Endless courses | Another course instead of an output | Every week ships something public |
| Never shipping | "Almost done" at the week-4 review | Cut scope and ship the smaller version |
| Burnout | Every evening for a month, then nothing | Plan 5–8 hours a week, not 20 |
| A job offer | The plan's next block no longer fits | Good news: rewrite the rest for the new role |

Tell one person what week 1's output is. A plan someone else knows about is harder to let slip.

</details>

## Next

There's no Day 101: week 1 of your plan starts tomorrow, and the [course index](../../index.md) maps any
posting or interview question back to its day. On day 90, search a job board as [Day 1](../../Phase_0_Start_Here/Day_001_ai_engineer_role/ai_engineer_role.md) did, add a column to your audit and score it again.
