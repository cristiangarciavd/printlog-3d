# Token budget

How the orchestrator and its subagents keep token use low. The owner works
under a usage limit; long sessions with many agents hit it, which stops
every running agent mid-task and wastes the work in flight.

## Rules

| Rule | Why |
|---|---|
| Status updates to the owner are 1-3 lines; never relay an agent's full report | The owner reads the issue/PR for details; repeating them doubles the tokens |
| Agent prompts point to the issue and `_docs/team/*.md` instead of restating them | Agents read those files anyway; restating costs tokens twice |
| Every agent prompt ends with "Reply in at most 10 lines: verdict, PR/links, only notable problems" | Long reports are read once and discarded; an agent only keeps it short when the prompt says so |
| Re-groom an issue only if its code context changed since it was groomed | Grooming is the most repeated step; a groomed issue usually stays valid |
| Batch docs reviews: one per milestone or per 3-4 merged tasks | Each review re-reads the docs it touches; fewer, larger reviews cost less |
| QA trusts green CI for the full suite and runs locally only the tests and scripts it needs; the orchestrator never asks QA for a full local run | The full local suite takes time and a lot of output |
| Engineers run the tests of the files they touch while working, and the full suite once (`-q`) before opening the PR; CI is the final check | Repeated full runs cost minutes and output each time |
| Pick the model per role (table below) | Most of the cost is model size; several roles rarely need the top model |
| Don't poll background work; wait for the completion notice | Each poll is a full turn |
| Resume a stopped agent with a message instead of starting a new one | A new agent re-reads all the context from scratch |
| Run at most 2 agents at once; one after a limit hit until the next reset | Parallel agents drain the limit faster and all die together when it is hit |
| Before stopping, push any unpushed agent commits | Stopping kills an agent's background jobs; pushed work survives |
| Keep long outputs (logs, generated PDFs) in files and report a path | Pasting them into chat costs tokens every time they are read |
| Every agent ends with its role's handoff block, and the orchestrator reads only that | A fixed, short shape is cheaper to read than free prose |
| Follow "When to spawn an agent" in `process.md`; small edits stay inline | A spawn re-reads the context from scratch, so a small job costs more as an agent |

## Model per role

| Role | Model | Why |
|---|---|---|
| Docs review | Sonnet | Reading diffs and summarizing them in the docs is routine |
| PM grooming | Sonnet; Opus when the issue involves a new dependency, an external API or a cross-task contract | Most grooming is routine; the exceptions need checking package versions, wheels or APIs |
| QA, simple tasks (docs or templates, thin wrappers over tested code, test-only changes) | Sonnet | The checks are mechanical and CI covers the rest |
| QA, rules and calculations (pricing and rounding, validation, auth and sessions, images, PDF) | Opus | These checks need independent reference implementations and careful reasoning |
| Engineering | Opus | A weaker implementation costs more in QA round trips than it saves |
| Research | Sonnet | Searching and summarizing sources is routine; the role file sets the quality bar |
| Spec review | Sonnet; Opus when the change touches pricing math, migrations or security | Most review rounds check consistency; the exceptions need recomputing examples and reasoning about data |

## When the limit is hit

Agents stop with a rate-limit error. After the reset, send each one a short
"continue from where you stopped" message. Progress notes live in the
orchestrator's memory so a new session can resume without re-reading history.
