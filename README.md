# agentic-devkit

**Stop re-explaining yourself to every coding agent. Put your terminal setup, reusable skills,
and durable guidance in git — shared by Claude Code, Codex, and Gemini/AGY on every machine.**

> The repo is called `agentic-devkit`, and so is its directory. The variable `MY_WORKFLOW_DIR`
> still points at it, kept for the tooling that already reads that name.

## In plain language

An AI coding agent starts every conversation as a stranger. It does not know
your projects, your shortcuts, your habits, or which machine it is sitting on. So you explain.
Then you explain again tomorrow, and again on your other laptop.

This repo is the fix. Think of it as **a memory and a toolbox that follow you around**:

- a **toolbox** of shell commands and AI skills, so "review this PR" or "clean up my branches"
  is one phrase instead of ten steps;
- a **memory** of who you are, what your machine is, and what your shorthand means, loaded
  automatically at the start of every conversation;
- all of it **in git**, so a new machine is one command and every change has an undo.

Nothing here is magic. It is plain files plus one trick: **symlinks**. A symlink is a signpost,
not a copy — `~/.agents/skills/some-skill` is a sign that says "the real file is in the repo".
Change the repo, the live skill changes. No reinstall, no copies drifting apart.

## Just ask your agent — paste this in

The fastest way to understand this repo is to let it explain itself. Open Claude, Codex, or Gemini **in this
repo** and paste:

```text
Read this repo's README.md, AGENTS.md, and docs/multi-agent.md.

Then, before changing anything:
1. Explain in plain language what this repo is and what installing it would actually
   change on my machine. No jargon — assume I have never heard of a symlink.
2. Check what I already have: is my shell wired up, are shared skills linked into
   ~/.agents and ~/.claude, are my global instruction files managed, do I have a private overlay
   repo and a private brain repo?
3. Based on what you found, tell me the single smallest next step for me, and what it
   would cost or risk.

Do not change anything until I say go.
```

It will look at your actual machine and answer for your situation. When you are ready, say
**"set up my agentic devkit"** — or run `./install.sh` directly. It installs shared skills and
native subagents for Claude, Codex, and AGY/Gemini, and tells you exactly what changed.

For fewer approval interruptions, opt into [machine interaction modes](docs/agent-modes.md):
`./install.sh --agent-mode agentic`. Modes preserve unrelated provider settings;
`interactive` and `auto` cover developer-led and unattended work. Provider differences
and project overrides are reported rather than silently enabling permission bypass.

Later, useful things to say: **"my Claude config is a mess"** (`a_sk_tame_claude` audits and
repairs it), or **"remember this"** (`a_sk_teach_claude` files what you just taught it in the
right place, permanently).

When the devkit itself gets in your way, say **"report an improvement"**. `a_sk_report_improvement`
files it as a GitHub issue on this repository rather than leaving it in a note on your machine, and
`a_r_l_improve_from_issues` works that backlog in a later pass. Reports from every machine land in
one place, so a gap three people hit becomes one issue with three voices. The tracker is public, so
the skill keeps the report generic and refuses to file anything that cannot be described without
private detail.

## Start here: fork it, do not clone it

**Fork on GitHub first, then clone your fork.**

This is a personal setup. The moment you use it you will want to change something: your paths,
your skills, your preferences. On a fork those are just commits on your own repo. On a plain
clone of someone else's repo you cannot push, so your changes pile up locally, and the first
`git pull` that touches the same lines becomes a conflict you did not ask for.

```bash
# 1. Fork on GitHub (button, top right)
# 2. Clone YOUR fork
git clone git@github.com:<you>/agentic-devkit.git ~/agentic-devkit
cd ~/agentic-devkit

# 3. Keep a link to the original so you can pull improvements later
git remote add upstream https://github.com/mahsanamin/agentic-devkit.git
```

## Install

```bash
./install.sh        # shell + Claude, Codex, Gemini/AGY, configured overlays, and guidance
source ~/.zshrc     # activate it in this terminal

# Optional: only one provider
./install.sh --provider codex
```

That is the whole install. The default is deliberately cross-provider no matter which agent runs
it: core assets, configured overlays, and generated global guidance are refreshed together. It is
safe to re-run and preserves handwritten guidance and shell settings. It maintains a guarded
startup hook so commands still load if an existing profile depends on a missing root repo,
and verifies command loading in a fresh shell. Then
**restart your agent CLIs** so they reload their assets.

Check it worked:

```bash
a_c_doctor   # green ticks, or what is wrong and the command that fixes it
```

## Keeping it up to date

**One command after every pull.** `install.sh` is the update command, not just the install
command — it re-links anything new and rebuilds your generated memory.
It also removes the links and generated agent files it made for a skill or agent that was
deleted from the repo, and nothing else (each checkout, core or overlay, prunes only its own).

```bash
cd ~/agentic-devkit
git pull                # your fork
./install.sh            # re-link skills/agents + rebuild memory
                        # then restart the agent CLI you use
```

If you forked and want improvements from the original:

```bash
git fetch upstream && git merge upstream/main
./install.sh
```

If you also have a private overlay (see below), update it the same way — `git pull` then
`./install.sh` inside that repo.

**When in doubt, `a_c_doctor`.** `install.sh` runs it at the end, too. It checks that your shell
loads the devkit, that the machine has a name, that the folders behind `cd_p` / `cd_w` / `cd_g`
exist, whether the devkit, the overlays or the root repo have updates waiting (it fetches from
each origin, `--offline` skips that), that every skill and agent is linked, and that the agent
guidance matches its sources. Missing assets, links aimed at an old checkout, and stale generated
guidance all point to the same machine-specific `install.sh` command, which refreshes them
together. Truly orphaned links still point to `a_c_doctor --fix`, which removes only links no
configured repo provides.
Use `a_c_doctor --fix --shell-only` to repair and verify command loading without refreshing
agent assets. If the command is unavailable, run `./install.sh --shell-only` from this checkout.
For an overlay, use `a_c_doctor set private overlay` or `a_c_doctor set org overlay`. Doctor
goes straight to the matching local path prompt, then asks for the Git URL only if the folder
needs cloning. Leave the path blank to skip. For a missing root repo, run
`a_c_doctor --configure root`.
`a_c_workflow_doctor` adds the checks that need your live shell, such as functions loaded from
the wrong clone, and then runs `a_c_doctor`.

Two rules that keep updates painless:

- **Edit the repo, never the symlink.** Editing through a link does reach the repo file, but the
  change sits there uncommitted and easy to lose.
- **Never copy a skill into a provider directory.** A copy is a second version that will drift.
  Installed items in `~/.claude/` and `~/.agents/skills` should be links.

## What you get

**Terminal and git workflow** — git worktree management, squash-merge-aware branch cleanup,
one-shot commit and push, process and port killers, macOS helpers. All on your PATH.

**AI skills** — open-format Agent Skills for the repetitive parts: commit, open a PR, review a PR,
raise test coverage, turn a rough idea into a clean automation prompt.

**Cross-provider subagents** — 40+ specialists (code review, debugging, refactoring, testing,
incident triage, and a full autonomous build pipeline). One canonical definition is installed
directly for Claude and rendered into native Codex TOML and AGY/Gemini Markdown.

**Managed guidance** — each provider's native global file becomes a *generated* file composed
from the same git-backed sources: `CLAUDE.md`, `AGENTS.md`, and `GEMINI.md` stay aligned.

## The part that makes a machine "agentic"

Most setups manage what an agent can *do*. This one also manages what it *knows*, in three
layers:

| Layer | Repo | What it holds |
|---|---|---|
| **Core** | this repo (public) | generic skills, agents, shell wiring |
| **Overlay** | your private repo | personal-only skills, **your machine's identity**, **your glossary** |
| **Brain** | your private repo | durable knowledge: projects, decisions, people, setups |

Only the core is required. Add the others when you feel the need.

`a_c_agent_memory` renders those sources once into `~/.agents/AGENTS.md`. Claude's global file imports it; Codex and Gemini get full copies of the same render:

```bash
a_c_agent_memory status   # what sources exist, are all files in sync?
a_c_agent_memory diff     # exactly what a rebuild would change
a_c_agent_memory build    # write Claude + Codex + Gemini guidance
```

Everything it writes sits between markers, and **anything you hand-wrote outside them is never
touched**. Two blocks are worth calling out:

- **Machine identity** — your machine gets a name, a stated role, and limits on what it may do
  unattended. Your agent can then say which machine it is on instead of guessing.
- **The glossary** — your shorthand mapped to the concrete thing. "review my PRs" resolves to a
  specific skill; "the stack" resolves to your actual containers. It grows from corrections:
  every time the wrong tool got picked, that is a missing row.

The full model, including the private brain and the self-learning loop, is in
[`docs/managed-claude.md`](docs/managed-claude.md). The provider compatibility model is in
[`docs/multi-agent.md`](docs/multi-agent.md).

## How it fits together

```
~/.zshrc
  └─ ~/my_settings/configs.profile     sets MY_WORKFLOW_DIR (points at this repo)
       └─ shell/generic.profile        loads sourced/*.sh, puts scripts/ on PATH

~/.claude/skills/*   ->  symlinks into  this-repo/skills/
~/.agents/skills/*   ->  the same skills for Codex + Gemini CLI
~/.gemini/config/skills/* -> the same skills for Antigravity/AGY
~/.claude/agents/*        -> symlinks into this-repo/agents/
~/.codex/agents/*.toml    -> generated Codex adapters from this-repo/agents/
~/.gemini/config/agents/* -> generated AGY adapters from this-repo/agents/
~/.gemini/agents/*        -> generated Gemini CLI adapters from this-repo/agents/

~/.claude/CLAUDE.md  ┐
~/.codex/AGENTS.md    ├─ generated from this-repo/memory/ + your overlay's machine/
~/.gemini/GEMINI.md   ┘
```

One variable, `MY_WORKFLOW_DIR`, is the root. Everything derives from it.

## Where to read next

| File | What it covers |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Canonical project instructions and naming convention |
| [`docs/multi-agent.md`](docs/multi-agent.md) | What is shared and what remains provider-specific |
| [`docs/managed-claude.md`](docs/managed-claude.md) | Managed vs unmanaged, the layers, generated memory, machine identity, the glossary, the private brain |
| [`skills/README.md`](skills/README.md) | The skill catalog |
| [`agents/README.md`](agents/README.md) | The subagent catalog |
| [`docs/worktree.md`](docs/worktree.md) | Worktree helpers |
| [`docs/task.md`](docs/task.md) | The ticket-to-worktree task workflow |
| [`docs/claude-sessions.md`](docs/claude-sessions.md) | The live sessions dashboard |
| [`docs/mac.md`](docs/mac.md) | macOS odds and ends |

## Never commit these

All gitignored by default: `~/my_settings/configs.profile`, `~/.aws_keys`, `~/.my_secrets`, any
`shell/<org>.<machine>.profile`, `.claude/settings.local.json`, and `tools/*/config.env`.
