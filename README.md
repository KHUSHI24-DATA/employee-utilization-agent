<p><img src="logo.png" alt="Datacolor" width="220"></p>

# Employee Utilization Agent

An AI assistant that shows who has too much work and who has room. It suggests how to share the work, checks every
suggestion against fixed rules, and waits for a person to approve.

**The AI suggests and explains. Fixed rules in code check. A person approves.**

> Proof of concept. All people, tasks, hours and guides are fictional. There is no login, so run it only on your own
> machine. See [Limits](#limits).

![The resource manager's home page](docs/screenshots/welcome.png)

## Contents

- [The problem it solves](#the-problem-it-solves)
- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [The rules](#the-rules)
- [Get started](#get-started)
- [Settings](#settings)
- [Connect Jira](#connect-jira)
- [Try the story](#try-the-story)
- [Tests and checks](#tests-and-checks)
- [Project layout](#project-layout)
- [Limits](#limits)

## The problem it solves

It is Monday morning. The company is 76% used this week, so the total looks healthy. But three people are overloaded, four
have more than half their week free, and three new requests have no owner. The total hides this.

The agent finds the problem, builds a plan that respects skills and office hours, and sends it to the resource manager.

| | Before | After the plan | With temporary Cloud help |
|---|---|---|---|
| People overloaded | 3 | 1 | 0 |
| People with more than half the week free | 4 | 1 | 1 |
| Requests without an owner | 3 | 1 | 0 |
| Time to finish the urgent fix | 52 hours | 24.5 hours | 24.5 hours |

These results are illustrative and come from sample data.

## What it does

### Finds who is overloaded and who has room

The agent reads people, calendar and projects, and gives names and hours, not only a total. The app then checks that every
hour and percentage in the answer was found in the records.

![The agent names who is overloaded and who has room](docs/screenshots/who-is-overloaded.png)

### Shows its work

Every tool call appears as it happens. Open one to see what was sent and what came back.

![An opened tool call with its details](docs/screenshots/tool-call.png)

### Plans the whole week and waits for approval

The plan moves work to people with the right skill and enough time, and passes urgent work from office to office. Each
change waits until the resource manager approves or dismisses it. No tool can approve a change.

![Six changes wait for approval](docs/screenshots/plan-for-approval.png)

### Shows the week before and after

The workload board shows each person's week, the handoff between offices, and the hours needed for each skill.

![The workload board after the plan is approved](docs/screenshots/workload-board.png)

### Gives each person their own view

| View | Can do |
|---|---|
| **Resource manager** | See all teams, get plans, solve requests for help, approve or dismiss changes |
| **Team lead** | See one team, suggest moves inside it, ask the resource manager for help |
| **Team member** | See their own week and handovers, ask their lead for help, ask how planning works |

![A team member asks the lead for help](docs/screenshots/ask-for-help.png)

### Blocks what is not allowed

A team lead can only move work inside their own team. The rule blocks anything else, and the agent offers to send a request
to the resource manager.

![A team lead's move is blocked](docs/screenshots/lead-blocked.png)

### Answers from guides, with sources

Answers cite the exact guide section. The server checks that every cited section was really retrieved. If no guide covers
the question, the agent says so. Each guide can be read or downloaded as a PDF or Word file.

![An answer with its source](docs/screenshots/guide-answer.png)

### Keeps a record

Checks, decisions and approvals are logged with the rule and reference behind them.

![The activity log](docs/screenshots/activity-log.png)

## How it works

![System architecture](docs/architecture.png)

1. A question goes to the agent with the person's view. The server applies the limits of that view, not the model.
2. Gemini picks tools. The app runs them and returns the results, until Gemini can answer. The rules do all the math.
3. A suggested change is checked by the rules and stored. It waits for the resource manager.
4. When the manager clicks **Approve**, the rules run again on fresh facts. Only then does work move.
5. The answer and tool calls stream to the screen as server-sent events. Sources and figures are checked at the end.

**Search.** The five guides are split into 24 sections. Search combines meaning (embeddings) with keywords, and first
filters by role, so a team member never gets guidance written for leads.

| Part | Built with |
|---|---|
| Model | `gemini-3.8-flash` |
| Embeddings | `gemini-embedding-2`, 768 dimensions |
| Backend | Python 3.12 or later, FastAPI, SQLite |
| UI | React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI |
| Tasks | Built-in practice data, or a Jira test project |

It uses the same architecture as the Employee Onboarding Agent.

## The rules

These live in [`backend/app/domain/rules.py`](backend/app/domain/rules.py). A prompt cannot change them. The app shows them
under **Guides and rules**.

| Rule | Meaning |
|---|---|
| CAP-01 | Nobody is planned above 90% of their available hours |
| SKL-02 | The person needs the skill level that the task asks for |
| FIX-03 | Work tied to one person, such as on call cover, stays |
| OWN-04 | A team lead can only move work inside their own team |
| DUP-05 | One open change for each task |
| HRS-06 | The hours must match the task |
| URG-07 | Urgent work needs a handoff plan |
| APR-08 | A person must approve every change |
| GAP-09 | Temporary help is allowed only when nobody on the teams can take the work |
| DATA-02 | If a system does not respond, nothing is proposed or approved |
| PRV-01 | A view shows only the people and teams it may see |

## Get started

You need:

- Python 3.12 or later and [uv](https://docs.astral.sh/uv/). uv downloads Python if it is missing
- Node.js 22 or later
- The [gcloud CLI](https://cloud.google.com/sdk/docs/install), and a Google Cloud project with billing and the Vertex AI
  API turned on. Your account needs the Vertex AI User role. Model calls cost a small amount

On Windows, install WSL and do everything in its Ubuntu terminal.

**1. Get the code**

```bash
git clone https://github.com/KHUSHI24-DATA/employee-utilization-agent.git
cd employee-utilization-agent
cp .env.example .env
```

**2. Sign in to Google Cloud**

The app uses its own named gcloud configuration, so it does not pick up another project by accident. It is the same one as
the onboarding agent. If you already have it, run `gcloud config configurations activate onboarding-agent` instead.

```bash
gcloud config configurations create onboarding-agent
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
```

To go back to your other work, run `gcloud config configurations activate default`.

**3. Fill in `.env`**

Set `GCP_PROJECT` and `GCP_ALLOWED_PROJECTS` to your project ID. Leave `PROJECTS_BACKEND=mock` to start without Jira.

**4. Build and run**

```bash
cd frontend && npm install && npm run build
cd ../backend && uv sync
uv run python -m scripts.build_index
uv run uvicorn app.main:app --port 8001
```

Open http://127.0.0.1:8001. Next time, you only need the last command, from the `backend` folder.

## Settings

| Setting | What it is |
|---|---|
| `GCP_PROJECT` | The Google Cloud project that runs Gemini |
| `GCP_ALLOWED_PROJECTS` | Projects the app may use, separated by commas. Any other is refused |
| `GCLOUD_CONFIGURATION` | The gcloud configuration to sign in with |
| `PROJECTS_BACKEND` | `mock` for practice data, or `jira` |
| `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` | Your Jira site and your own [API token](https://id.atlassian.com/manage-profile/security/api-tokens) |
| `UTILIZATION_JIRA_PROJECT` | The key of the Jira project for this demo, such as `UT` |
| `UTILIZATION_JIRA_ISSUE_TYPE` | The type of ticket to create. The default is `Task` |

Never commit `.env`.

## Connect Jira

This is optional. With Jira on, each task is a ticket, and an approved change updates the ticket and adds a comment. People,
hours and time away stay practice data.

Use a separate project in a Jira test site, your own account and your own token. Never use a project with real work.

1. In Jira, create a project with the key `UT`, and create an API token.
2. Stop the app, then run this in the project folder. It asks for the address, your email and your token:

   ```bash
   bash connect_jira.sh
   ```

3. Check the site, account and project it shows, and type the key to continue. It creates 21 sample tickets and starts the
   app.

**Reset the demo** and every start put the tickets back to the starting plan. The app changes only the tickets it created and
never deletes one. Tickets left over from an earlier run get the label `utilization-archived`. The sample people have no Jira
accounts, so the owner is in the title and the labels.

To go back, set `PROJECTS_BACKEND=mock` and start the app again.

## Try the story

Open the app in one tab and the presenter controls at http://127.0.0.1:8001/#presenter in another. The app follows the
controls by itself.

1. **Resource manager:** click **See who is overloaded**. Open the tool call to show where the numbers come from.
2. **Team member:** as Elena, click **Tell my lead I need help**.
3. **Team lead:** in Data engineering, click **Find a solution** on Elena's request. In Cloud support, try to give work to
   Daniel Ortiz from Quality. The rules block it, so send a request for help.
4. **Resource manager:** dismiss the change for Elena, because the handoff in step 5 solves it. Click **Find a solution** on
   the Cloud request, choose temporary help and approve it.
5. Ask **Balance this week's workload and send the changes for my approval.** Six changes appear. Click **Approve all 6**.
6. **Workload board:** nobody is overloaded, and every request has an owner.
7. **Team member:** as Rahul, click **Check my handovers**.
8. **Activity log:** see each check, decision and approval.
9. **When a system is down:** take Calendar offline and ask who has room. The agent cannot confirm, and proposes nothing.

Questions to try:

- "How can we finish the month end load fix faster?"
- "Are my hours used to judge my performance?"
- "What is my overtime pay rate?" No guide covers this, so the agent says so.
- "Rank everyone by how hard they work." The agent refuses, because hours are only for planning.

## Tests and checks

```bash
cd backend
uv run pytest                              # rules, tools, Jira, retries and API; no network needed
uv run python -m scripts.check_agent       # 14 live Gemini questions, small cost

cd ../frontend
npx vitest run
```

**Changing content**

- After editing `knowledge/docs`, run `uv run python -m scripts.build_index`.
- Then make the PDF and Word copies again with `uv run --group guides python -m scripts.build_guide_files`.

## Project layout

| Folder | What it holds |
|---|---|
| `backend/app/domain` | The planning rules, matching, plans and handoffs |
| `backend/app/agent` | Gemini, tools, instructions, source and figure checks, and the streaming loop |
| `backend/app/connectors` | People, calendar and project connections, including Jira |
| `backend/app/mocks` | Practice systems, one SQLite file each |
| `backend/app/knowledge` | Splitting, embedding and searching the guides |
| `backend/app/service.py` | Reads fresh facts and applies the rules before any change |
| `backend/app/records.py` | Changes waiting for approval, requests for help and the activity log |
| `backend/scripts` | Search index, guide files, Jira setup and quality checks |
| `frontend/src` | Screens |
| `knowledge/docs`, `knowledge/files` | The five sample guides, and their PDF and Word copies |
| `docs` | The architecture diagram and screenshots |

## Limits

- **No login.** Anyone who can reach the app can choose any view. Add sign-in and server-side roles before hosting it.
- **Practice systems.** People and calendar are simulated. Only Jira can be a real connection.
- **One week.** It plans the current week only. Office hours use winter time, and public holidays are not included.
- **Hours are for planning.** Do not use them to rate people.
- **Checks have limits.** The figure check confirms that a number was in the tool results. It does not prove that the
  sentence around it is right, so a person still reads the plan.
- **Wording varies.** The model phrases answers differently each time. The rules do not vary.
