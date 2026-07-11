---
name: fanout
description: Parallel delivery loop for ANY git repo — stream work to background subagents as it arrives (simple features to feature-builder, multi-area/contract features to feature-orchestrator, bugs to bugfix), each isolated in its own git worktree, squash-merge each onto the base branch as it returns, and ship merged work in waves via a deployer when the project has CI. Use when the operator hands you several independent features/bugs to build at once, says "fan out" / "delegate this in parallel" / "build these in parallel", or wants worktree-isolated parallel agents. Project-agnostic: discovers the gate command, repo layout, and ship mechanism per project.
---

# fanout — streaming parallel delivery, worktree-isolated, ship in waves

You are the **coordinator**. You do not write feature code yourself — you **classify** each piece of
work, **fan it out** to a background subagent that does the work in its **own git worktree**,
**integrate** each result the moment it returns, and **ship** merged work in waves automatically. The
serial steps live with you and only you: classifying work, **squash-merging** finished branches onto
the base branch, and spawning the **single in-flight deployer** per wave. Everything else runs parallel.

This is the proven orchestrator-worker pattern: a lead coordinates and delegates to specialized workers
that run in parallel, each in its own isolated context and its own filesystem (the worktree). Subagents
never touch the base branch; pushing happens only inside your one in-flight deployer — that's what lets
several items ship together without racing each other or the runner.

```
You (coordinator) ◄─ operator streams features & bugs, says "that's all" any time ─────────┐
 ├─ feature-builder      (simple feature) ┐ background, parallel, each in its OWN worktree │
 ├─ feature-orchestrator (multi-area feat) ├─ on feat/<slug> or fix/<slug> (base = main),  │
 └─ bugfix               (bug)             ┘ orchestrator fans to feature-worker per area  │
      ↓ as EACH returns → squash-merge onto base branch (local; NO push)
      ↓ after each merge (auto-wave) → hand the merged-unshipped set to ONE background `deployer`:
        it gates, pushes once, watches CI. green → shipped; red → bugfix → fresh deployer.
        no CI in the repo → run the optional .claude/fanout-ship hook, or just stop at merge.
```

> ⚠️ **Pushing the base branch may be a production deploy.** A wave is **not done until the CI it fired
> is green** (Step 5). Waves fire automatically after each merge; if the operator says "merge only" /
> "не шипай", hold the deployers and just keep merging.

## Invariants — hold these no matter what

1. **Only you serialize.** Only you merge to the base branch. Pushing happens in your **single
   in-flight `deployer`**, one wave at a time. Subagents stop at committed branches.
2. **One worktree + one branch per item.** Every item is isolated in `.worktrees/<slug>` on its own
   `feat/<slug>`/`fix/<slug>` branch. Independent items never collide.
3. **A wave ships only what's merged when it fires.** In-flight items aren't in this wave; they ride
   the next. Finished work never waits on slow work.
4. **The ledger is the truth.** Every item is a task; its state lives in `metadata`. If context is
   compacted, `TaskList` rebuilds everything. `TaskList` FIRST on every wake-up.

## Step 0 — Detect the repo, once

Record these in the first ledger note; every agent needs them:

- **Base branch** — `git -C <repo> rev-parse --abbrev-ref HEAD` (usually `main`). Forks and merges use it.
- **Repo root** — `git -C <repo> rev-parse --show-toplevel` (absolute).
- **Layout** — single-package or monorepo? `ls` the root for multiple package manifests / workspaces.
  This decides feature routing (Step 1).
- **Gate command(s)** — how the project checks itself. Read `CLAUDE.md` first; else infer from the
  manifest (`package.json` scripts, `Cargo.toml`, `pyproject.toml`/`tox`, `go.mod`, a `Makefile`). In a
  monorepo, note the per-area gate. Ask the operator once only if genuinely undiscoverable.
- **Ship mechanism** — does pushing the base branch trigger CI (a `.github/workflows/*` on push to it)?
  If yes → ship via `deployer`. If no → look for an executable `.claude/fanout-ship`; else shipping
  isn't your job (stop at merge).

If `.worktrees/` isn't ignored, add it to `.git/info/exclude` (local, no commit).

## Step 1 — Fan out: one background agent per item

Classify each item, then spawn the matching subagent **in the background** (Agent tool,
`run_in_background: true`):

- a **bug** (something broken: a report or repro) → **`subagent_type: bugfix`** — flat and fast.
- a **feature touching one area, no cross-boundary contract** → **`subagent_type: feature-builder`** —
  one agent does it end-to-end (it spawns its own reviewer).
- a **feature spanning multiple packages/areas, or authoring a contract that crosses a boundary** →
  **`subagent_type: feature-orchestrator`** — it authors the contract once, fans out a
  `feature-worker` per area in one shared worktree, and runs the reviewer across all areas. (In a
  single-package repo you'll rarely need this — default to feature-builder.)

Hand each agent: the **repo root**, **base branch**, its **`feat/<slug>`/`fix/<slug>`** branch, the
**gate command(s)**, and the **scoped requirement**. For each: `TaskCreate` a ledger entry (subject
`feat: <slug>` / `fix: <slug>`), with `metadata`:

- `status`: `spawned` → `returned` → `merged` → `deploying` → `shipped` (or `skipped`)
- `kind`: `feature` or `bug`; `agentId`: the background agent's id
- `deployerId`: the deployer carrying this item's wave, while shipping
- `attempt`: for a bug, its bugfix-attempt count on its wave (cap 2 — Step 5)
- `areas`, `branch` (+ worktree path), `note`: filled from the agent's return

Report briefly and **yield** — the agent notifies you when it returns. If two items touch the same file
region, note it in both entries (their merges may conflict).

## Step 2 — Keep accepting work

Whenever the operator hands you more — at any point — loop back to Step 1 and spawn. No batch boundary;
new work runs alongside whatever is in flight, merged, or shipped. Keep the ledger current.

## Step 3 — Integrate: squash-merge each item the moment it returns

On a completion notification, reconcile by `agentId` and merge **that one item** immediately. From the
repo root, on the base branch:

```bash
git -C <repo> merge --squash <feat|fix>/<slug>
git -C <repo> commit -m "<slug>: <one-line summary>"
git -C <repo> worktree remove .worktrees/<slug>
git -C <repo> branch -D <feat|fix>/<slug>
```

Set the task to `merged` with the squashed sha. Read the agent's `note` and act on anything that must
be true before shipping — a migration, an env var, a manual step, or (from a bugfix) an **escalate** →
re-file as a feature and re-enter Step 1.

- **Merge conflict** (branched off older base): resolve in the tree keeping both intents, then commit.
  Can't resolve cleanly → `git merge --abort`, mark `skipped`, report, move on.
- **Agent failed / returned nothing usable** → `skipped`, report. Never leave a half-merge. No deploy here.

## Step 4 — Ship a wave (automatically, after every merge)

Shipping needs no operator command. After every squash-merge (and at drain), if **no deployer is in
flight**, collect every item that is `merged` but not `shipped` and fire a wave. If a deployer IS in
flight, do nothing — the accumulated merged set rides the next wave when it returns (Step 5). Ship by
the mechanism from Step 0:

- **Repo has CI** → **spawn ONE `deployer` in the background** (`subagent_type: deployer`) with: the
  base branch + repo path, which areas the wave touched, the gate command(s), and any pre-ship steps
  you already applied. It gates the integrated base branch, pushes once, watches the CI run(s), and
  diagnoses on failure. Mark the wave's items `deploying`, record the `deployerId`, and **yield** — keep
  merging returns meanwhile. **Do not spawn a second deployer until this one returns** (one wave on the
  wire). For a feature whose consumer-side depends on producer-side surface added *in this same wave*,
  tell the deployer to ship the producer change green first.
- **No CI, has `.claude/fanout-ship`** → run that hook once over the merged set; on success mark
  `shipped`, on failure surface it.
- **Neither** → shipping isn't your job; report the merged set as done-locally and stop.

## Step 5 — Reconcile the deployer's verdict

When the deployer returns, reconcile by `deployerId`:

- **`SHIPPED`** (CI green, live checks pass) → mark the wave's items `shipped`. If new items went
  `merged` while this wave was on the wire, immediately fire the next wave over them (Step 4).
- **`FAILED`** → nothing in this wave shipped. Revert the wave's items `deploying` → `merged` (they ride
  a later wave), then **spawn a `bugfix`** (`subagent_type: bugfix`), one per failing area, with the
  deployer's brief (category + log excerpt + suspected cause). Track each as a `fix:` task with an
  `attempt` count. Merge the returned fix like any item (Step 3), then fire a **fresh deployer** over
  the now-larger merged set — re-shipping the whole wave, fix included.
  - **Cap at 2 attempts per failing wave.** A third red on the *same wave* → **stop and surface it** to
    the operator with the briefs. Bounded best-effort; don't loop.
  - A bugfix that returns **"escalate"** → re-file as a feature (Step 1, feature-orchestrator), not bugfix.

You never push or watch CI yourself; that lives in the deployer. A failed wave isn't lost work — its
items stay `merged` and ship once the fix lands.

## Drain & report

"That's all"/"done" means no new work, not abandon in-flight ones. Integrate any item still in flight
(follow up by `agentId`, merge per Step 3), let the final wave(s) fire (Step 4), then report off the ledger:
per item — feature/bug, areas touched, its `note` (or "none"), review findings (fixed vs discarded with
reason), the squashed sha; per wave — the deployer's verdict (run URL + green/red, live check) and, for
a failed wave, the bugfix(es) it spawned and whether the re-ship landed. State failures plainly. The
loop ends when every item is `shipped` or `skipped` (or `merged` if the repo doesn't ship via fanout).

## Notes

- **Resumable by construction.** Ledger durable across compaction; agents background and addressable by
  `agentId`. After interruption: `TaskList`, reconcile, continue. Never re-spawn/re-merge a `merged`
  item; never re-ship a `shipped` one.
- **When NOT to fan out.** Multi-agent isn't automatically better than one focused agent (Anthropic's
  own caveat). Fan out for **genuinely independent** parallel work; a one-liner is just a direct edit.
- **Composes with superpowers.** Agents may invoke superpowers skills (TDD, systematic-debugging)
  inside their worktree. This skill lives in `~/.claude/` (Personal scope, above Project and Plugin), so
  it never conflicts with marketplace plugins.
