# Claude profiles

Each account keeps a permanent named command, such as `claudePersonal` or
`claudeAlternate`. `activate` chooses which of those profiles the plain `claude`
command opens. It never exchanges credentials between profiles.

## Preserve the original sign-in

Give the existing default account a name before activating another profile:

```sh
a_c_claude_profile add claudePersonal --current
```

Choose a name that identifies the account already signed in. This creates a
named launcher for the existing setup. It does not move or copy credentials,
settings, history, sessions, or macOS Keychain entries. The original setup stays
in `~/.claude`, and its account metadata stays in `~/.claude.json`.

If you activate another profile before doing this, `activate` names the original
sign-in `claudeOriginal` for you (set `A_CLAUDE_ORIGINAL_NAME` to pick another
name) and says so. It stops instead if that name is already used by something
else.

The original profile continues to supply the shared skills, agents, hooks and
base settings for other profiles. Naming it does not change those links.

## Add and sign in to another account

```sh
a_c_claude_profile add claudeAlternate
a_c_claude_profile auth claudeAlternate
```

`auth` runs subscription browser login for that profile and then shows its account
status. Check that the displayed account matches the command's name. Naming a
profile does not select an account in the browser. Authentication does not change
the active default.

## Select the default

```sh
a_c_claude_profile activate claudeAlternate
```

Both `claude` and `claudeAlternate` now open the alternate account's existing
profile. `claudePersonal` still opens the original account. To select it again:

```sh
a_c_claude_profile activate claudePersonal
```

Show the current selection or list the profiles:

```sh
a_c_claude_profile activate
a_c_claude_profile list
```

Activation applies to new launches. It does not change running sessions. Child
sessions keep their parent's account even when the default changes. Independent
profiles carry `CLAUDE_CONFIG_DIR`. The original profile leaves that variable
unset to preserve its macOS Keychain entry and carries
`A_CLAUDE_PROFILE_ORIGINAL=1` instead. An explicit `CLAUDE_CONFIG_DIR` takes
priority over that marker. Task and zellij command launchers preserve both.

The devkit's `scripts/claude` dispatcher must come before the installed Claude
executable on `PATH`. The normal devkit shell profile already adds that directory
first. The dispatcher finds and calls the installed executable, leaving the
vendor installation and updater untouched. With no active selection, it passes
through to the original command. `A_CLAUDE_REAL_BIN` can explicitly select the
vendor executable if needed.

Existing named launchers continue to use their own configuration directory.
Re-run `add <name>` to refresh a launcher without changing its login.

## Edit settings in Vim

```sh
a_c_claude_profile config claudeAlternate
```

This always opens Vim, regardless of `EDITOR` or `VISUAL`. Changes must be a valid
JSON object before they are saved. Named profiles edit `settings.profile.json`,
which is merged over the shared settings on launch. The original profile edits
its existing `~/.claude/settings.json` directly.

To set or remove an environment override without opening Vim:

```sh
a_c_claude_profile config claudeAlternate env EXAMPLE_SETTING=value
a_c_claude_profile config claudeAlternate env EXAMPLE_SETTING=
```

A profile's explicit authentication overrides, such as an API key in its own
settings, still apply. Do not add them when the profile should use its subscription.

## Generate a portable token for Docker or another VM

Run this yourself in an interactive terminal:

```sh
a_c_claude_profile auth claudeAlternate --token
```

This runs `claude setup-token`. Authorize the intended account in the browser
once. The generated token is reusable for a year unless revoked, so you do not
repeat browser login on every launch. The helper hides the token from terminal
output and saves it to `~/.claude-profiles/claudeAlternate/.portable-token`, with
file mode `0600`. It does not change the profile's local login or activate it as
the default.

To generate another token into a different file:

```sh
a_c_claude_profile auth claudeAlternate --token --output "$HOME/another-claude-token"
```

To copy the already saved token for transfer:

```sh
a_c_claude_profile export-token claudeAlternate "$HOME/docker-claude-token"
```

If the profile has an imported login token, `export-token` copies that token.
Otherwise it copies the generated `.portable-token`. The destination directory
must already exist. Generation and export refuse to replace existing files or
symbolic links. Failed or cancelled generation does not publish a token file.
The file contains only the raw token, not a shell assignment or a Docker
environment file.

## Use the same named command on another machine

Both machines need the updated devkit. The destination also needs Claude Code,
Python 3, jq, and an existing `~/.claude` setup to share.

On the source machine, copy the saved token to the clipboard without printing it:

```sh
a_c_claude_profile token claudeAlternate
```

It copies the same token `export-token` would, using `pbcopy` on macOS, `wl-copy`
on Wayland, or `xclip` / `xsel` on X11.

On the destination, create the same named profile if it does not already exist:

```sh
a_c_claude_profile add claudeAlternate
```

Then start its hidden import prompt:

```sh
a_c_claude_profile auth claudeAlternate --import-token
```

Paste the token into that terminal prompt and press Enter. No characters appear
while pasting. Do not paste it into a chat or run `cat` to display it. Clipboard
history or synchronization tools may retain secrets, so clear the clipboard after
importing and avoid clipboard managers when handling tokens.

Launch the account with its permanent command:

```sh
claudeAlternate
```

The import saves `~/.claude-profiles/claudeAlternate/.login-token` with mode `0600`.
Only that profile's process and its child processes receive the token. It is not
exported into your shell, written to a shell startup file, or added to settings.
On every launch with an imported token, the profile's `.claude.json` is marked as
having finished first-run setup, so Claude Code skips its welcome and login screens.
Other profiles and the active default stay unchanged. Generating a
`.portable-token` remains separate and never changes the `.login-token` binding.

If the token was securely transferred as a private file instead, import it with:

```sh
a_c_claude_profile auth claudeAlternate --import-token "$HOME/claude-token"
```

The source file must be a regular file private to your user, such as mode `0600`,
not a symbolic link. Import copies it and leaves the source unchanged. An existing
imported token is never replaced. The original sign-in registered with `--current`
cannot receive an imported token; use an independent profile instead.

To switch an imported profile to ordinary browser login, run
`a_c_claude_profile auth claudeAlternate`. A successful login removes its imported
token binding; a failed login keeps it. Use this command rather than `/login`
inside a token-authenticated session when changing future launches.

## Use a runtime secret in Docker without a named profile

Transfer the token securely, for example with `scp`, to a VM you control. Keep it
outside repositories and restrict access to your user. Mount it read-only into the
container, or use your container platform's secret mechanism. An entrypoint can
read the mounted file without placing the token in shell history:

```sh
export CLAUDE_CODE_OAUTH_TOKEN="$(cat /run/secrets/claude_token)"
exec claude "$@"
```

Use this in the container's entrypoint, not a Dockerfile build step. Never put the
token in an image, build argument, repository, pasted message, or command-line
argument. Anyone who obtains the file can use its account until the token expires
or is revoked. Keep shell tracing off when reading it.

For this entrypoint approach, run the installed vendor executable directly, or
use the devkit dispatcher with no activated profile. Named launchers clear
inherited authentication variables, including `CLAUDE_CODE_OAUTH_TOKEN`. To use a
named command inside the container, import the token into that profile as
described above instead of relying on the entrypoint's environment.

Saved token files are plain text, not encrypted. Mode `0600` limits access to the
file's owner, but does not protect against root or software running as that user.

Local and container usage share the subscription's limits. Tokens can expire or
be revoked. Token authentication does not support Remote Control or claude.ai
connectors; locally configured MCP servers still work.

Official references:
- https://code.claude.com/docs/en/authentication#log-in-with-multiple-accounts
- https://code.claude.com/docs/en/authentication#generate-a-long-lived-token

## Remove a launcher

```sh
a_c_claude_profile remove claudeAlternate
```

This keeps the profile folder and its login. `--purge` also deletes that profile's
local files and any generated or imported tokens. Removing a token file does not
revoke copies already transferred elsewhere. The active profile cannot be removed
until another profile is activated, and the original sign-in cannot be purged by
this command.
