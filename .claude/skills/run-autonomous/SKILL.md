---
name: run-autonomous
description: Use when the author says they will be away or unavailable and asks for independent work until a date ("/run-autonomous 2027-01-04"), when they come back or end that period ("/run-autonomous stop", "voltei"), or to see the state of the period ("/run-autonomous status"). Also when an hourly AUTONOMOUS HEARTBEAT prompt arrives. Argument - an end date (YYYY-MM-DD), stop or status.
argument-hint: "[YYYY-MM-DD | stop | status]"
---

# run-autonomous

Keeps the program of the project memory moving while the author is away. Nobody types, so a session-only cron wakes the
session every hour. Decisions take the recommended option and are recorded; every improvement is committed locally, and
pushed only if the author allowed it; at the first usage-limit refusal everything pauses; a report waits for the author. When the author comes back, the
skill hands over the report and asks the pending decisions one round at a time.

`AGENTS.md` (once milestone M0 creates it), the approved design in `docs/superpowers/specs/` and the memory rules are
binding. Autonomous mode changes **who decides** (the
recommended option instead of the author). It does not change **what is allowed**. A hard rule is never an option to
take by default.

### Never while the author is away

No approval, default or recommended option covers these. Queue them in "Perguntas para o autor":

- **Real money.** No real order on any venue, no `trade run --live`, no `trade resume`, no `mode = "live"`, no higher or
  looser limit or guard. Backtest, simulation and paper are free to run. Orders on a testnet or demo account only if the author
  created the keys and asked for that test.
- **Wallet.** No transaction, approval or signature, no signing page, no key or seed phrase, on any chain.
- **Spending and contracts.** No subscription, purchase or sign-up; no acceptance of terms; no message to a venue, a vendor or
  KyberSwap.
- **The author's machines.** The recorder and the live bot run on the same server as the RTX 3090. Whatever the author started
  there or on the PC keeps running: do not stop, restart, update or reconfigure it, and change nothing in its folder, service or
  store over SSH. Reading its status is fine. Do not edit the author's `config.toml` or `.env`, and never print a secret.
- **Design approval.** Until the author approves the design document, write no package code: research, notes and the document
  itself may go on. A later change to an approved design also waits for the author.
- **Publishing.** No PyPI release, GitHub release or change of repository settings. No pull request merge, except the pull request
  of a milestone whose tests, CI and independent review have all passed (allowed by the author on 2026-12-24).
- **Restricted data.** Nothing from `data/vendor/`, `data/store/` or a source without `redistribute` enters a commit.

If a live bot is running and looks wrong (a breach, a missing stop, no heartbeat), use only what stops risk:
`crypto-quant trade halt`. Record it first in the report under `## Segurança — ação do autor`.

## 1. Argument

| Argument | Do |
|---|---|
| `YYYY-MM-DD` | Section 2, start. If a period is already active, this is an extension: update the date in memory and replace the cron |
| `stop` | Section 6 |
| `status` | Section 7 |
| none | If the request names a date, use it. Otherwise ask for the end date once: the author is still present |

The period ends at 23:59 local time of the end date.

## 2. Start

1. Read `MEMORY.md`, the STATE block of the running-tasks note ("RESUME HERE") and the notes it links. List what is
   running (workflow run IDs, branches, worktrees) and what is queued, with the trigger of each queued item.
2. Write the period to memory. These are two notes; update them if `MEMORY.md` already lists them ("AUTHOR AWAY",
   "NO QUESTIONS"), otherwise create them:
   - `project`: the author's words verbatim, the end date, the cron ID, the report path, and "work alone, best efforts".
   - `feedback`: "never ask until <date>; take the recommended option everywhere, gates included, except the list
     "Never while the author is away"; commit after every improvement". Add whether pushing is allowed: yes only if the
     author's words for this period say so.
   Put both at the top of `MEMORY.md`, and their dates in the STATE block.
3. **Report.** Use the path that memory names. If memory names none, create
   `.superpowers/sdd/<start-date>-autonomous/report-for-author.md`. `.superpowers/` must be git-ignored: check with
   `git check-ignore .superpowers/x` before the first write. The repository is public; the report stays local and is never pushed. Write it in pt-BR, in sections: `## Em andamento (<data, hora>)`, `## Concluído`
   (commits per branch), `## Decisões tomadas por padrão`, `## Perguntas para o autor`, `## Resultados de
   estudos que mudaram`, `## Segurança — ação do autor`.
4. **Heartbeat.** Call `CronCreate` with `cron: "17 * * * *"` (local time) and `recurring: true`, and use the template of section 3 as
   the prompt. Delete any older heartbeat first (`CronList`, `CronDelete`). Record the new ID in the `project` note.
   - A recurring cron expires after 30 days: it fires once more, with a note that this is the last run. If the period
     goes on beyond that, create a new cron on that last fire.
   - The cron is session-only. If the session ends, section 8 applies.
5. **Never leave the session idle.** If nothing is running and a queued item's trigger is met, launch it now
   (section 3, step 6).
6. Tell the author in one message, in pt-BR:
   - the period and the next heartbeat time (from the `CronCreate` result, not from the cron expression);
   - what is running, and what comes next;
   - the report path;
   - "/run-autonomous stop" to end the period.
   Ask nothing after this message.

## 3. Heartbeat

Cron prompt template. Fill in the dates; the text stays in English:

```text
AUTONOMOUS HEARTBEAT (author away until <END>; "<author's words>"). Follow section 3 of
.claude/skills/run-autonomous/SKILL.md: date check, runs, follow-ups, push, graphify, launch next, memory + report.
Never ask questions. No real order, wallet action or purchase. If nothing changed, end the turn with one line.
```

On each fire, in order:

1. **Date.** If the end date is past, run section 6 up to step 3. The pending questions wait for the author.
2. **Limit.** If the STATE block says "paused at usage limit", go to section 5, step 3, and do nothing else.
3. **Runs.** Count each workflow's `journal.jsonl` lines (`started` and `result`, joined by key). Then read the branch
   logs and ledgers.
   - **Ended:** read its result, then do the follow-up that memory gives for it: merge, gate, next launch.
   - **Running:** while the session's background-task reminders still list a run as running, it is running, even if
     it is quiet. A GPU agent can be silent for hours.
   - **Stalled:** the reminders no longer list the run, it never sent a completion notification, and its journal has
     `started` lines without `result` lines. Resume it with `Workflow({scriptPath, resumeFromRunId})`. Never start a
     second copy of a run. A run from an earlier session follows section 8.
4. **Commit, and push only if allowed.** Commit finished work on its branch. If the `project` note says that pushing is allowed,
   push every branch with new commits: `git push origin <branch>`, with `-u` for a new branch. Otherwise leave the commits local
   and list the branches in the report.
   - Never force-push, and never push to `main`.
   - If the push is rejected because the remote moved, run `git pull --no-rebase --no-edit origin <branch>`, then push
     again.
   - If that pull stops on a conflict, resolve it only when every conflicting file belongs to work you did. Otherwise
     run `git merge --abort`, leave the branch unpushed, and queue the conflict in "Perguntas para o autor".
5. **Deliveries.** After a relevant delivery, and once `src/` exists, run `graphify update docs` and `graphify update src`
   from the repository root, with `PYTHONUTF8=1`. They run locally only, never with an API key.
6. **Launch next.** Do this when nothing is running, or when a free slot does not compete with the running jobs:
   - launch the next queued item whose trigger is met, in the order that memory gives;
   - run at most one GPU job per card: the local RTX 5060 Ti and the remote RTX 3090 (section 9) can run in parallel when both
     are free. A local GPU job needs no other `python.exe` in `nvidia-smi`;
   - timings and benchmarks need an idle machine: on the server not while the live bot runs;
   - a large task goes through the superpowers chain first: brainstorm, spec, builder check, plan, then an execution
     workflow.
7. **Record.** Update the STATE block and the report: run IDs, commits, what ended, and what is next.
8. If nothing changed, end the turn with one line ("heartbeat HH:MM: nada mudou; N runs em andamento").

## 4. Decisions without the author

Never call `AskUserQuestion`, and never end a turn on a question. Sort each decision into one of three kinds:

| Kind | Example | Do |
|---|---|---|
| A choice with a recommended option | design gate, spec option, execution method, tolerance | Take the recommended option. Record it where it lives (the spec's decision table, the ledger, the changelog), and add one line to "Decisões tomadas por padrão" |
| A fact only the author knows | which venue accounts exist, a personal limit, tax status, consent already given | Do not guess, and keep the safest default (paper, free sources). In the spec, ledger or changelog, write "não é possível determinar" and what is missing. Queue the question in "Perguntas para o autor" with evidence and a recommended answer, and go on with everything that does not depend on it |
| Outside what was authorised | the list "Never while the author is away", push to `main`, force-push, publishing a package, deleting branches or worktrees that others use, sending content to an external service | Do not do it. Queue it as a question |

Approval of one item does not extend to the next. A study that refutes its hypothesis is published as refuted; never change
its rule, sample or trial count to get a better result.

## 5. Usage limit

The account's usage percentage is not visible to the session. Treat the first refusal as the 98 % mark:

1. At the first agent or workflow refused for a usage or rate limit, launch nothing new and do not retry in a loop.
2. Stop the runs whose agents are being refused (`TaskStop`). A run that is still making progress keeps running. In
   the STATE block, write "paused at usage limit", the time, and a "to resume" list: each stopped run ID with its
   script path, then each refused launch, which has no run ID yet and stays queued.
3. On each later heartbeat, resume the first entry of the "to resume" list, and only that one: by `resumeFromRunId`
   for a run, finished agent calls coming back from cache, or as a new launch for a queued item.
   - If it is refused again, stop and wait for the next heartbeat.
   - If it runs, remove it from the list. Resume the next entry on each heartbeat, and clear the pause once the list
     is empty. Until then, step 2 of section 3 keeps sending the heartbeat here.
4. If the author gives a source for the percentage (a status line or a file), read it before each launch and pause at
   98 %.

## 6. Stop or return

Run this on `stop`, at the end date, or when the author says they are back ("voltei", "estou de volta"). A
`status` call, or a request the author sends during the period without saying they are back, does not end it: answer
it, do the request, and keep the period running.

1. Delete the heartbeat (`CronList`, `CronDelete`). Running workflows keep running.
2. Mark the period ended in both memory notes, with the date. Keep the notes; they are the record. Only "never ask"
   ends. The other rules the author gave during the period stay in force, such as commit after each
   improvement and graphify after each delivery, unless the author's words tied them to the absence.
3. Finish the report: a final `## Resumo` with what was done per branch, the study results that changed, what
   is still running, the open items and the security notices.
4. If the author is present, give the summary in pt-BR, then ask the pending decisions iteratively:
   - Use `AskUserQuestion`, at most 4 questions per round.
   - Each question stands on its own: it names the file and item, and gives the evidence in one line.
   - The recommended option comes first.
   - Apply each round's answers at once (commit; push if allowed), and save them in a decisions note in memory.
   - Then ask the next round, until "Perguntas para o autor" is empty.
   - The author's free-text answers and new requests come before the remaining questions.

## 7. Status

Report in pt-BR, as a short table: the period and the time left, the cron ID and its next run, each run (what it is,
where it is, its last commit), the queue with its triggers, the last heartbeat, and whether the session is paused at the
usage limit. Change nothing.

## 8. Session restart

The cron and the `resumeFromRunId` cache die with the session. In a new session, if memory shows an active period whose
date has not passed:

1. Recreate the heartbeat (section 2, step 4) and record the new ID. Update the content of the existing memory notes;
   do not rename them, because other notes link to them by name.
2. Runs from the old session cannot be resumed. Read each run's ledger and branch log to find its last approved task.
   Then save a copy of its script whose task list starts after that task, and launch the copy with the same `args`.
   Launch one run per heartbeat, under the GPU and idle-machine rules of section 3, step 6. Never start again from the
   beginning on top of committed work.
3. Note the restart in the report and in a one-line message to the author, who may read it later.

## 9. Remote GPU (RTX 3090)

[`tools/gpu_remote.py`](../../../tools/gpu_remote.py) builds a fresh wheel, sends it with `tests/`, `tools/` and
`pyproject.toml` to the author's server (SSH alias `gpu`, key login only), runs `pytest -m gpu` or a command there, and brings
the log, `results/` and the exit code back to `build/gpu-runs/<run>/`. It needs a `pyproject.toml` with `uv.lock`, an importable
`crypto_quant` and CuPy in the `gpu` extra, so it works only from milestone M0 on.

```bash
uv run python tools/gpu_remote.py                                   # pytest -m gpu
uv run python tools/gpu_remote.py -- -m "gpu and not slow" -x       # other pytest arguments
uv run python tools/gpu_remote.py --command "<cmd> --out results/x.json"   # a benchmark or a sweep; write under results/
uv run python tools/gpu_remote.py --root <worktree> ...             # build and send another checkout
uv run python tools/gpu_remote.py --attach <run>                    # follow an earlier run again
```

1. **Check that the card is free**, right before each launch:
   `ssh -o BatchMode=yes gpu "nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv"` must list no process.
   The lock of the script covers only the runs of this project. Other projects of the author use the same card from their
   own folders: on the server touch only `~/crypto-quant-gpu` and the runs of this project. If the card is busy, wait for the next heartbeat.
2. **When to use it:** GPU tests, GPU benchmarks, and large sweeps or bootstraps that do not fit or would block the local card.
   The CPU stays the reference: compare a sample of the results within the stated tolerance.
3. **Leave room for the bot and the recorder.** The server has 15 GB of memory and little free disk. While either of them runs
   there, start a job only if `free -g` and `df -h ~` leave it at least 4 GB of memory and 10 GB of disk after the job's own needs.
   Large CPU backtests stay on the PC.
4. **Launch it in the background** and record the run ID in the STATE block. A lost connection, a timeout or a closed session
   does not stop the remote run: use `--attach`, never a second copy.
5. **Send only synthetic or openly licensed data.** Never use `--include` for `data/vendor/`, `data/store/`, `config.toml` or
   `.env`.
6. **Do not use `--pause-service`.** Stopping a service on the server needs the author's approval for this project.
7. Exit codes: the payload's own; 21 build, 22 transfer, 23 remote setup, 24 run lost, 25 timeout. If the server is out of reach
   (22 or 24), record it, go on with the local card or the CPU, and try again on a later heartbeat.

## Red flags

| Thought | Do instead |
|---|---|
| "One quick question is cheaper than a wrong default" | Take the recommended option and record it; queue it if it is a fact only the author knows |
| "I will commit it all at the end" | Commit after every improvement; push too if the period allows it |
| "It is only 25 USD, the limits cover it" | No real order while the author is away, whatever the size |
| "The key is there, so live testing is allowed" | A key is not a permission; stay in paper |
| "The 3090 must be free by now" | Check it right before the launch; other projects share it |
| "The limit has surely reset; relaunch everything" | Resume one run, then one per heartbeat |
| "That run looks stuck; start it again" | Resume it by run ID; never start a second copy |
| "The commits explain themselves" | Update the STATE block and the report every time something changes |
| "Nothing is queued, so I can stop" | Check the triggers again, then write a clear "done" state in the STATE block |
| "The study would pass with one more filter" | That is one more trial; keep the declared rule and report the result |
