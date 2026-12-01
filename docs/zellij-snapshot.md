# Saving and restoring zellij sessions

`a_c_zellij_snapshot` records every zellij session, its tabs, and what each pane is
running, so a crash or reboot does not lose your layout or your agent sessions.

After a reboot, zellij either lists old sessions as EXITED or does not list them at
all. Resurrecting an EXITED session brings the tabs back with every command pane
suspended, and pressing Enter on a Claude pane starts a new, unrelated session. A
restore from the snapshot avoids both problems.

## Setup (once per machine)

```bash
a_c_zellij_snapshot install            # hourly cron job, plus a first save now
a_c_zellij_snapshot install --every 30 # every 30 minutes instead
a_c_zellij_snapshot status             # is the job installed, when was the last save
```

## After a restart

```bash
a_c_zellij_snapshot list               # what will come back
a_c_zellij_snapshot restore -n         # dry run
a_c_zellij_snapshot restore            # every saved session that is not running
a_c_zellij_snapshot restore work ideas # only these sessions
zellij attach work
```

Run `restore` from a plain terminal, not from inside a zellij session.

## What each pane comes back as

| The pane was running | It restarts as |
|---|---|
| Claude Code | `claude --resume <same session id>`, in the same folder, with the same `CLAUDE_CONFIG_DIR` profile and the flags `--model`, `--permission-mode`, `--name`, `--remote-control`, `--add-dir`, `--effort`, `--agent`, `--settings`, `--mcp-config`, `--dangerously-skip-permissions` |
| Codex | `codex resume <same thread id>`, in the same folder |
| any other command | the same command line, in the same folder |
| an idle shell | a shell in the same folder |

When the command exits, the pane drops to an interactive shell in its folder, so the
tab stays usable. Tab names, tab order, the active tab, and split panes inside a tab
are kept. Floating panes come back as normal panes.

How the session id is found: Claude writes `<config dir>/sessions/<pid>.json` with the
session id of each running process. If that file has been cleaned up, the id comes from
`--resume` on the command line, or else from the newest transcript for that folder that
no other live Claude owns (marked `session_id_guessed` in the snapshot). For Codex, the
id is the newest interactive thread for the pane's folder in Codex's state database,
updated after the process started. If none is found, the original command is re-run.

## Which sessions are kept

- A running session is captured fresh on every save.
- A session that is not running now is kept if the machine has restarted since it was
  last seen. That covers the crash case, where zellij may not list it at all.
- A session that disappeared during the same boot (you closed or deleted it) is
  dropped. Drop one by hand with `a_c_zellij_snapshot forget <name>`.
- `restore` leaves running sessions alone. `restore --force <name>` kills and rebuilds
  one.

## Files

Under `${XDG_STATE_HOME:-~/.local/state}/a_c_zellij_snapshot/`:

| File | What it is |
|---|---|
| `snapshot.json` | the current snapshot |
| `history/` | the last 48 snapshots |
| `launchers/<session>/` | the layout and pane start scripts written by the last restore |
| `save.log` | output of the cron job |

## Limits

- Linux and macOS. On Linux, pane processes are found through `/proc`. On macOS
  they are found with `ps`, `lsof` and `sysctl`, and only your own processes
  can be read, which covers everything in your zellij sessions.
- On macOS the cron job needs the `TMPDIR` of your shell to find zellij's
  sessions. `install` copies it into the job, so run `install` from a normal
  terminal. If macOS asks whether `cron` may access files, allow it.
- Environment variables set by hand in a shell, and scrollback, are not restored.
- A re-run command starts again from the beginning. A long job (a build, a server) is
  restarted, not continued.
