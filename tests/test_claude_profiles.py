#!/usr/bin/env python3
"""Profile routing and authentication tests. All accounts and tokens are fixtures."""

import importlib.util
import json
import os
from pathlib import Path
import pty
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "scripts/a_c_claude_profile"
TOKEN_HELPER = ROOT / "scripts/a_s_claude_profile_token.py"
FAKE_TOKEN = "sk-ant-oat01-" + "fixture_not_a_real_token_" * 3
spec = importlib.util.spec_from_file_location("profile_token", TOKEN_HELPER)
profile_token = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile_token)


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="claude-profile-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.home = self.base / "user's home"
        self.main = self.home / ".claude"
        self.main.mkdir(parents=True)
        self.profiles = self.home / "named profiles"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.vendor = self.base / "vendor"
        self.vendor.mkdir()
        self.native = self.vendor / "claude"
        self.native.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, subprocess, sys\n"
            "if sys.argv[1:] == ['spawn-child']:\n"
            "    if os.environ.get('FAKE_ACTIVATE_PROFILE'):\n"
            f"        subprocess.run(['bash', {str(COMMAND)!r}, 'activate', os.environ['FAKE_ACTIVATE_PROFILE']], check=True, stdout=subprocess.DEVNULL)\n"
            "    child = subprocess.run(['claude', 'child'], check=True, text=True, capture_output=True)\n"
            "    print(json.dumps({'config': os.environ.get('CLAUDE_CONFIG_DIR'), 'child': json.loads(child.stdout)}))\n"
            "    sys.exit(0)\n"
            "if sys.argv[1:] == ['auth', 'login', '--claudeai']:\n"
            "    if os.environ.get('FAKE_LOGIN_RECORD'):\n"
            "        with open(os.environ['FAKE_LOGIN_RECORD'], 'w') as record:\n"
            "            json.dump({'token': os.environ.get('CLAUDE_CODE_OAUTH_TOKEN')}, record)\n"
            "    sys.exit(int(os.environ.get('FAKE_LOGIN_EXIT', '0')))\n"
            "elif sys.argv[1:] == ['auth', 'status']:\n"
            "    print(json.dumps({'loggedIn': True, 'email': 'fixture@example.test'}))\n"
            "elif sys.argv[1:] == ['setup-token']:\n"
            f"    print('\\033[32m{FAKE_TOKEN}\\033[0m', flush=True)\n"
            "    sys.exit(int(os.environ.get('FAKE_TOKEN_EXIT', '0')))\n"
            "else:\n"
            "    print(json.dumps({'args': sys.argv[1:], 'config': os.environ.get('CLAUDE_CONFIG_DIR'),\n"
            "        'original': os.environ.get('A_CLAUDE_PROFILE_ORIGINAL'),\n"
            "        'key': os.environ.get('ANTHROPIC_API_KEY'), 'token': os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'),\n"
            "        'subagent': os.environ.get('CLAUDE_CODE_SUBAGENT_MODEL'), 'force': os.environ.get('CLAUDE_CODE_SUBAGENT_MODEL_FORCE'),\n"
            "        'route_binary': os.environ.get('A_CLAUDE_MODEL_ROUTE_BIN')}))\n"
        )
        self.native.chmod(0o700)
        self.main.joinpath("settings.json").write_text(json.dumps({
            "env": {"ANTHROPIC_API_KEY": "fixture-settings-key", "EDITOR_HINT": "kept"},
            "permissions": {"allow": ["Read"]},
        }))
        self.main.joinpath("history.jsonl").write_text("fixture main history\n")
        self.main.joinpath(".credentials.json").write_text("fixture original credentials\n")
        self.home.joinpath(".claude.json").write_text(json.dumps({
            "oauthAccount": {"emailAddress": "fixture@example.test"},
            "mcpServers": {"fixture": {"command": "true"}},
        }))
        self.env = os.environ.copy()
        for key in ("CLAUDE_CONFIG_DIR", "A_CLAUDE_REAL_BIN", "CLAUDE_CODE_OAUTH_TOKEN", "A_CLAUDE_PROFILE_ORIGINAL",
                    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL",
                    "CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE",
                    "A_CLAUDE_ROUTED_SUBAGENT_MODEL", "A_CLAUDE_MODEL_ROUTE_BIN"):
            self.env.pop(key, None)
        self.env.update({
            "HOME": str(self.home),
            "A_CLAUDE_PROFILES_DIR": str(self.profiles),
            "A_CLAUDE_PROFILE_BIN": str(self.bin),
            "PATH": os.pathsep.join([str(ROOT / "scripts"), str(self.bin), str(self.vendor), os.environ["PATH"]]),
        })

    def run_command(self, *args, ok=True, env=None):
        result = subprocess.run(["bash", str(COMMAND), *args], env=env or self.env,
                                cwd=self.home, text=True, capture_output=True, timeout=10)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def launch(self, executable="claude", *args, env=None):
        result = subprocess.run([executable, *args], env=env or self.env,
                                cwd=self.home, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def setup_profiles(self):
        self.run_command("add", "claudeOriginal", "--current")
        self.run_command("add", "claudeAlpha")
        self.run_command("add", "claudeBeta")

    def test_inactive_dispatcher_preserves_vendor_behavior(self):
        env = self.env | {"ANTHROPIC_API_KEY": "fixture-shell-key", "CLAUDE_CODE_OAUTH_TOKEN": "fixture-shell-token"}
        result = self.launch("claude", "a prompt with spaces", "--flag", env=env)
        self.assertEqual(result["args"], ["a prompt with spaces", "--flag"])
        self.assertIsNone(result["config"])
        self.assertEqual(result["key"], "fixture-shell-key")
        self.assertEqual(result["token"], "fixture-shell-token")
        self.assertFalse(self.profiles.exists())

    def test_adopting_original_preserves_every_existing_file(self):
        paths = list(self.main.rglob("*")) + [self.home / ".claude.json"]
        before = {p: p.read_bytes() for p in paths if p.is_file()}
        self.run_command("add", "claudeOriginal", "--current")
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.assertEqual(self.launch("claudeOriginal")["config"], None)
        self.run_command("add", "claudeOriginal")
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.run_command("add", "claudeOtherOriginal", "--current", ok=False)

    def test_activation_names_unnamed_original_and_requires_existing_profile(self):
        self.run_command("add", "claudeAlpha")
        self.run_command("activate", "doesNotExist", ok=False)
        self.assertFalse(self.profiles.joinpath("claudeOriginal").exists())
        out = self.run_command("activate", "claudeAlpha").stdout
        self.assertIn("claudeOriginal", out)
        self.assertTrue(self.profiles.joinpath("claudeOriginal", ".original").exists())
        self.assertEqual(self.launch("claudeOriginal")["config"], None)
        self.assertEqual(self.launch()["config"], str(self.profiles / "claudeAlpha"))
        self.run_command("add", "claudeAlpha", "--current", ok=False)

    def test_activation_stops_when_default_original_name_is_taken(self):
        self.run_command("add", "claudeOriginal")
        self.run_command("add", "claudeAlpha")
        self.run_command("activate", "claudeAlpha", ok=False)
        self.assertFalse(self.profiles.joinpath(".active").exists())

    def test_activation_never_changes_named_accounts_or_histories(self):
        self.setup_profiles()
        alpha = self.profiles / "claudeAlpha"
        beta = self.profiles / "claudeBeta"
        for directory in (alpha, beta):
            directory.joinpath("history.jsonl").write_text(directory.name)
            directory.joinpath(".credentials.json").write_text("fixture-" + directory.name)
        self.run_command("activate", "claudeAlpha")
        self.assertEqual(self.launch()["config"], str(alpha))
        self.run_command("activate", "claudeBeta")
        self.assertEqual(self.launch()["config"], str(beta))
        self.assertEqual(self.launch("claudeAlpha")["config"], str(alpha))
        self.assertEqual(self.launch("claudeOriginal")["config"], None)
        self.run_command("activate", "claudeOriginal")
        self.assertEqual(self.launch()["config"], None)
        self.assertEqual(self.launch("claudeBeta")["config"], str(beta))
        self.assertIn("claudeOriginal", self.run_command("activate").stdout)
        for directory in (alpha, beta):
            self.assertEqual(directory.joinpath("history.jsonl").read_text(), directory.name)
            self.assertEqual(directory.joinpath(".credentials.json").read_text(), "fixture-" + directory.name)
        self.assertEqual(self.main.joinpath(".credentials.json").read_text(), "fixture original credentials\n")

    def test_explicit_config_keeps_parent_profile(self):
        self.setup_profiles()
        self.run_command("activate", "claudeBeta")
        env = self.env | {"CLAUDE_CONFIG_DIR": "/fixture/explicit-parent"}
        self.assertEqual(self.launch(env=env)["config"], "/fixture/explicit-parent")
        self.assertEqual(self.launch("claudeOriginal", env=env)["config"], None)
        self.assertEqual(self.launch("claudeAlpha", env=env)["config"], str(self.profiles / "claudeAlpha"))

    def test_child_keeps_parent_account_when_another_default_is_active(self):
        self.setup_profiles()
        self.run_command("activate", "claudeBeta")
        for launcher, expected in (("claudeOriginal", None),
                                   ("claudeAlpha", str(self.profiles / "claudeAlpha"))):
            with self.subTest(launcher=launcher):
                result = self.launch(launcher, "spawn-child")
                self.assertEqual(result["config"], expected)
                self.assertEqual(result["child"]["config"], expected)
                self.assertEqual(result["child"]["original"], "1" if expected is None else None)
        env = self.env | {"A_CLAUDE_PROFILE_ORIGINAL": "1"}
        result = self.launch("claudeAlpha", "spawn-child", env=env)
        self.assertEqual(result["child"]["config"], str(self.profiles / "claudeAlpha"))
        self.assertIsNone(result["child"]["original"])
        env["CLAUDE_CONFIG_DIR"] = "/fixture/explicit-parent"
        result = self.launch("claude", "spawn-child", env=env)
        self.assertEqual(result["child"]["config"], "/fixture/explicit-parent")
        self.assertIsNone(result["child"]["original"])

    def test_original_parent_keeps_account_after_first_activation(self):
        self.setup_profiles()
        result = self.launch("claude", "spawn-child", env=self.env | {"FAKE_ACTIVATE_PROFILE": "claudeBeta"})
        self.assertIsNone(result["config"])
        self.assertIsNone(result["child"]["config"])
        self.assertEqual(result["child"]["original"], "1")
        self.assertEqual(self.launch()["config"], str(self.profiles / "claudeBeta"))

    def test_legacy_launcher_does_not_follow_active_default(self):
        self.setup_profiles()
        self.run_command("activate", "claudeBeta")
        legacy = self.bin / "claudeLegacy"
        legacy.write_text('#!/bin/sh\nexport CLAUDE_CONFIG_DIR=/fixture/legacy\nexec claude "$@"\n')
        legacy.chmod(0o700)
        self.assertEqual(self.launch("claudeLegacy")["config"], "/fixture/legacy")

    def test_named_launcher_clears_shell_auth_and_merges_settings(self):
        self.run_command("add", "claudeAlpha")
        env = self.env | {"ANTHROPIC_API_KEY": "fixture-key", "CLAUDE_CODE_OAUTH_TOKEN": "fixture-token"}
        result = self.launch("claudeAlpha", "--resume", "session with spaces", env=env)
        self.assertIsNone(result["key"])
        self.assertIsNone(result["token"])
        self.assertEqual(result["args"], ["--resume", "session with spaces"])
        settings = json.loads(self.profiles.joinpath("claudeAlpha/settings.json").read_text())
        self.assertNotIn("ANTHROPIC_API_KEY", settings["env"])
        self.assertEqual(settings["env"]["EDITOR_HINT"], "kept")
        self.assertEqual(stat.S_IMODE(self.profiles.joinpath("claudeAlpha/settings.json").stat().st_mode), 0o600)
        metadata = json.loads(self.profiles.joinpath("claudeAlpha/.claude.json").read_text())
        self.assertNotIn("oauthAccount", metadata)
        self.assertIn("fixture", metadata["mcpServers"])

    def test_profiles_recompute_model_routes_without_changing_auth(self):
        self.setup_profiles()
        settings = self.profiles / "claudeAlpha/settings.profile.json"
        settings.write_text(json.dumps({"model": "fixture-profile-model", "env": {
            "ANTHROPIC_BASE_URL": "https://gateway.example.test"}}))
        env = self.env | {"CLAUDE_CODE_SUBAGENT_MODEL": "fixture-parent-model",
                          "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1",
                          "A_CLAUDE_ROUTED_SUBAGENT_MODEL": "fixture-parent-model"}
        result = self.launch("claudeAlpha", env=env)
        self.assertEqual(result["subagent"], "fixture-profile-model")
        self.assertEqual(result["force"], "1")
        self.assertIsNone(result["route_binary"])
        self.assertIsNone(self.launch("claudeBeta", env=env)["subagent"])
        self.assertIsNone(self.launch("claudeOriginal", env=env)["subagent"])
        source = self.private_token()
        self.run_command("auth", "claudeAlpha", "--import-token", str(source))
        self.run_command("activate", "claudeAlpha")
        result = self.launch("claude", "--model", "fixture-cli-model", env=env)
        self.assertEqual(result["subagent"], "fixture-cli-model")
        self.assertEqual(result["token"], FAKE_TOKEN)
        self.assertIsNone(result["route_binary"])
        result = self.launch("claudeAlpha", "spawn-child", env=env)
        self.assertEqual(result["child"]["subagent"], "fixture-profile-model")
        self.assertEqual(result["child"]["token"], FAKE_TOKEN)

    def test_shell_and_remote_select_profile_before_routing(self):
        self.setup_profiles()
        self.main.joinpath("settings.json").write_text(json.dumps({"env": {
            "ANTHROPIC_BASE_URL": "https://gateway.example.test"}}))
        alpha = self.profiles / "claudeAlpha"
        alpha.joinpath("settings.profile.json").write_text(json.dumps({"model": "fixture-profile-model"}))
        self.run_command("activate", "claudeAlpha")
        env = self.env | {"MY_WORKFLOW_DIR": str(ROOT), "A_CLAUDE_REMOTE_CONTROL": "off",
                          "A_CLAUDE_JSON": str(self.home / ".claude.json"), "A_ROOT_DIR": ""}
        commands = (
            ("bash", "-c", '. "$MY_WORKFLOW_DIR/sourced/claude.sh"; claude "a prompt"'),
            (str(ROOT / "scripts/a_c_claude_remote"), str(self.home), "a prompt"),
        )
        for executable, *args in commands:
            with self.subTest(executable=executable):
                result = self.launch(executable, *args, env=env)
                self.assertEqual(result["config"], str(alpha))
                self.assertEqual(result["subagent"], "fixture-profile-model")
                self.assertEqual(result["args"], ["a prompt"])

    def test_vim_wins_over_editor_and_visual(self):
        self.run_command("add", "claudeAlpha")
        vim = self.bin / "vim"
        vim.write_text('#!/bin/sh\nprintf \'{"env":{"FROM_VIM":"yes"}}\\n\' >"$1"\n')
        vim.chmod(0o700)
        env = self.env | {"EDITOR": "/fixture/must-not-run", "VISUAL": "/fixture/must-not-run"}
        self.run_command("config", "claudeAlpha", env=env)
        settings = json.loads(self.profiles.joinpath("claudeAlpha/settings.profile.json").read_text())
        self.assertEqual(settings["env"]["FROM_VIM"], "yes")
        self.run_command("add", "claudeOriginal", "--current")
        self.run_command("config", "claudeOriginal", env=env)
        self.assertEqual(json.loads(self.main.joinpath("settings.json").read_text())["env"]["FROM_VIM"], "yes")

    def test_auth_is_profile_specific_and_does_not_activate(self):
        self.setup_profiles()
        self.run_command("activate", "claudeBeta")
        self.run_command("auth", "claudeAlpha")
        self.assertEqual(self.launch()["config"], str(self.profiles / "claudeBeta"))
        self.run_command("auth", "claudeOriginal")
        self.run_command("auth", "claudeAlpha", env=self.env | {"FAKE_LOGIN_EXIT": "7"}, ok=False)
        self.run_command("auth", "claudeAlpha", "--token", "--unknown", ok=False)
        self.run_command("auth", "claudeAlpha", "--unknown", ok=False)

    def test_remove_protects_active_and_original_profiles(self):
        self.setup_profiles()
        self.run_command("activate", "claudeAlpha")
        self.run_command("remove", "claudeAlpha", "--purge", ok=False)
        self.assertTrue(self.bin.joinpath("claudeAlpha").exists())
        self.run_command("remove", "claudeOriginal", "--purge", ok=False)
        self.assertTrue(self.main.joinpath("history.jsonl").exists())
        self.run_command("remove", "claudeBeta")
        self.assertTrue(self.profiles.joinpath("claudeBeta").exists())

    def test_native_override_cannot_recurse_into_dispatcher(self):
        env = self.env | {"A_CLAUDE_REAL_BIN": str(ROOT / "scripts/claude")}
        self.run_command("_default", env=env, ok=False)
        self.run_command("add", "claudeAlpha")
        env["A_CLAUDE_REAL_BIN"] = str(self.bin / "claudeAlpha")
        self.run_command("_default", env=env, ok=False)
        env["A_CLAUDE_REAL_BIN"] = str(self.native)
        self.assertIsNone(self.launch(env=env)["config"])

    def test_export_is_private_no_clobber_and_never_prints_token(self):
        self.run_command("add", "claudeAlpha")
        saved = self.profiles / "claudeAlpha/.portable-token"
        saved.write_text(FAKE_TOKEN + "\n")
        saved.chmod(0o600)
        destination = self.base / "docker-token"
        result = self.run_command("export-token", "claudeAlpha", str(destination))
        self.assertNotIn(FAKE_TOKEN, result.stdout + result.stderr)
        self.assertEqual(destination.read_text(), FAKE_TOKEN + "\n")
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
        self.run_command("export-token", "claudeAlpha", str(destination), ok=False)
        self.assertEqual(destination.read_text(), FAKE_TOKEN + "\n")
        alias = self.base / "symlink-token"
        alias.symlink_to(destination)
        self.run_command("export-token", "claudeAlpha", str(alias), ok=False)
        saved.chmod(0o644)
        self.run_command("export-token", "claudeAlpha", str(self.base / "unsafe"), ok=False)
        saved.unlink()
        saved.symlink_to(destination)
        self.run_command("export-token", "claudeAlpha", str(self.base / "unsafe"), ok=False)

    def test_token_copies_to_clipboard_and_never_prints_it(self):
        self.run_command("add", "claudeAlpha")
        self.run_command("token", "claudeAlpha", ok=False)
        saved = self.profiles / "claudeAlpha/.portable-token"
        saved.write_text(FAKE_TOKEN + "\n")
        saved.chmod(0o600)
        tools = self.base / "clipboard tools"
        tools.mkdir()
        record = self.base / "clipboard"
        for name in ("pbcopy", "wl-copy", "xclip", "xsel"):
            tool = tools / name
            tool.write_text(f'#!/bin/sh\nprintf "%s " "{name}" "$@" > "$CLIP_ARGS"\ncat > "$CLIP_RECORD"\n')
            tool.chmod(0o700)
        env = self.env | {"PATH": os.pathsep.join([str(tools), self.env["PATH"]]), "DISPLAY": ":fixture",
                          "CLIP_ARGS": str(self.base / "clipboard-args"), "CLIP_RECORD": str(record)}
        env.pop("WAYLAND_DISPLAY", None)
        result = self.run_command("token", "claudeAlpha", env=env)
        self.assertNotIn(FAKE_TOKEN, result.stdout + result.stderr)
        self.assertEqual(record.read_text(), FAKE_TOKEN)
        expected = "pbcopy" if sys.platform == "darwin" else "xclip -selection clipboard"
        self.assertEqual(self.base.joinpath("clipboard-args").read_text().strip(), expected)
        saved.chmod(0o644)
        record.unlink()
        self.run_command("token", "claudeAlpha", env=env, ok=False)
        self.assertFalse(record.exists())

    def private_token(self, name="source-token", token=FAKE_TOKEN):
        source = self.base / name
        source.write_text(token + "\n")
        source.chmod(0o600)
        return source

    def test_import_from_file_is_private_no_clobber_and_profile_specific(self):
        self.setup_profiles()
        self.run_command("activate", "claudeBeta")
        source = self.private_token()
        before = self.main.joinpath(".credentials.json").read_bytes()
        result = self.run_command("auth", "claudeAlpha", "--import-token", str(source))
        self.assertNotIn(FAKE_TOKEN, result.stdout + result.stderr)
        saved = self.profiles / "claudeAlpha/.login-token"
        self.assertEqual(saved.read_text(), FAKE_TOKEN + "\n")
        self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o600)
        self.assertEqual(self.launch("claudeAlpha")["token"], FAKE_TOKEN)
        alpha_state = json.loads(self.profiles.joinpath("claudeAlpha/.claude.json").read_text())
        self.assertIs(alpha_state["hasCompletedOnboarding"], True)
        self.assertIn("fixture", alpha_state["mcpServers"])
        self.assertIsNone(self.launch()["token"])
        self.assertEqual(self.launch()["config"], str(self.profiles / "claudeBeta"))
        self.assertEqual(self.launch("claudeBeta")["token"], None)
        beta_state = json.loads(self.profiles.joinpath("claudeBeta/.claude.json").read_text())
        self.assertNotIn("hasCompletedOnboarding", beta_state)
        self.assertEqual(before, self.main.joinpath(".credentials.json").read_bytes())
        self.assertIn("imported token configured", self.run_command("list").stdout)
        self.run_command("auth", "claudeAlpha", "--import-token", str(source), ok=False)
        self.assertEqual(saved.read_text(), FAKE_TOKEN + "\n")
        self.run_command("auth", "claudeOriginal", "--import-token", str(source), ok=False)
        self.assertFalse(self.profiles.joinpath("claudeOriginal/.login-token").exists())
        self.run_command("auth", "claudeBeta", "--import-token", str(source), "extra", ok=False)

    def test_import_rejects_unsafe_sources_and_destinations(self):
        self.run_command("add", "claudeAlpha")
        source = self.private_token()
        source.chmod(0o644)
        self.run_command("auth", "claudeAlpha", "--import-token", str(source), ok=False)
        source.chmod(0o600)
        alias = self.base / "token-symlink"
        alias.symlink_to(source)
        self.run_command("auth", "claudeAlpha", "--import-token", str(alias), ok=False)
        invalid = self.private_token("invalid-token", "not-a-token")
        result = self.run_command("auth", "claudeAlpha", "--import-token", str(invalid), ok=False)
        self.assertNotIn("not-a-token", result.stdout + result.stderr)
        saved = self.profiles / "claudeAlpha/.login-token"
        self.assertFalse(saved.exists())
        saved.symlink_to(self.base / "missing-target")
        self.run_command("auth", "claudeAlpha", "--import-token", str(source), ok=False)
        self.assertTrue(saved.is_symlink())
        result = subprocess.run([str(self.bin / "claudeAlpha")], env=self.env,
                                cwd=self.home, text=True, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(FAKE_TOKEN, result.stdout + result.stderr)

    def test_imported_token_overrides_shell_only_in_its_named_process(self):
        self.setup_profiles()
        source = self.private_token()
        self.run_command("auth", "claudeAlpha", "--import-token", str(source))
        env = self.env | {"CLAUDE_CODE_OAUTH_TOKEN": "unrelated-shell-token", "ANTHROPIC_API_KEY": "shell-key"}
        self.assertEqual(self.launch("claudeAlpha", env=env)["token"], FAKE_TOKEN)
        self.assertIsNone(self.launch("claudeAlpha", env=env)["key"])
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], "unrelated-shell-token")
        self.assertEqual(self.launch(env=env)["token"], "unrelated-shell-token")
        for name in ("claudeBeta", "claudeOriginal"):
            with self.subTest(name=name):
                result = self.launch(name, env=env | {"CLAUDE_CODE_OAUTH_TOKEN": FAKE_TOKEN})
                self.assertIsNone(result["token"])
                self.assertIsNone(result["key"])

    def test_imported_profile_children_and_config_only_launches_keep_token(self):
        self.setup_profiles()
        self.run_command("activate", "claudeBeta")
        source = self.private_token()
        self.run_command("auth", "claudeAlpha", "--import-token", str(source))
        result = self.launch("claudeAlpha", "spawn-child")
        self.assertEqual(result["child"]["token"], FAKE_TOKEN)
        self.assertEqual(result["child"]["config"], str(self.profiles / "claudeAlpha"))
        env = self.env | {"CLAUDE_CONFIG_DIR": str(self.profiles / "claudeAlpha"),
                          "A_CLAUDE_PROFILE_ORIGINAL": "1", "CLAUDE_CODE_OAUTH_TOKEN": "stale-server-token"}
        result = self.launch(env=env)
        self.assertEqual(result["token"], FAKE_TOKEN)
        self.assertIsNone(result["original"])
        self.run_command("activate", "claudeAlpha")
        self.assertEqual(self.launch()["token"], FAKE_TOKEN)
        self.assertIsNone(self.launch("claudeBeta")["token"])
        self.assertNotIn(FAKE_TOKEN, self.bin.joinpath("claudeAlpha").read_text())
        self.assertNotIn(FAKE_TOKEN, self.profiles.joinpath("claudeAlpha/settings.json").read_text())

    def test_browser_login_only_removes_imported_binding_after_success(self):
        self.run_command("add", "claudeAlpha")
        source = self.private_token()
        self.run_command("auth", "claudeAlpha", "--import-token", str(source))
        saved = self.profiles / "claudeAlpha/.login-token"
        record = self.base / "login-environment.json"
        env = self.env | {"FAKE_LOGIN_RECORD": str(record), "CLAUDE_CODE_OAUTH_TOKEN": "inherited-token"}
        self.run_command("auth", "claudeAlpha", env=env | {"FAKE_LOGIN_EXIT": "7"}, ok=False)
        self.assertIsNone(json.loads(record.read_text())["token"])
        self.assertEqual(saved.read_text(), FAKE_TOKEN + "\n")
        self.run_command("auth", "claudeAlpha", env=env)
        self.assertIsNone(json.loads(record.read_text())["token"])
        self.assertFalse(saved.exists())
        self.assertIsNone(self.launch("claudeAlpha")["token"])
        self.assertEqual(source.read_text(), FAKE_TOKEN + "\n")

    def test_export_prefers_imported_token_and_generation_keeps_binding(self):
        self.run_command("add", "claudeAlpha")
        imported = FAKE_TOKEN + "imported"
        source = self.private_token(token=imported)
        self.run_command("auth", "claudeAlpha", "--import-token", str(source))
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--token")
        self.assertEqual(status, 0, output)
        self.assertNotIn(imported, output)
        self.assertNotIn(FAKE_TOKEN, output)
        self.assertEqual(self.profiles.joinpath("claudeAlpha/.portable-token").read_text(), FAKE_TOKEN + "\n")
        self.assertEqual(self.profiles.joinpath("claudeAlpha/.login-token").read_text(), imported + "\n")
        self.assertEqual(self.launch("claudeAlpha")["token"], imported)
        destination = self.base / "exported-imported-token"
        self.run_command("export-token", "claudeAlpha", str(destination))
        self.assertEqual(destination.read_text(), imported + "\n")

    def test_paste_import_hides_token_and_rejects_invalid_or_noninteractive_input(self):
        self.run_command("add", "claudeAlpha")
        self.run_command("auth", "claudeAlpha", "--import-token", ok=False)
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--import-token", terminal_input="invalid-secret\n")
        self.assertNotEqual(status, 0)
        self.assertNotIn("invalid-secret", output)
        self.assertFalse(self.profiles.joinpath("claudeAlpha/.login-token").exists())
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--import-token", terminal_input=FAKE_TOKEN + "\n")
        self.assertEqual(status, 0, output)
        self.assertNotIn(FAKE_TOKEN, output)
        self.assertNotIn("fixture_not_a_real_token", output)
        self.assertIn("input hidden", output)
        self.assertEqual(self.launch("claudeAlpha")["token"], FAKE_TOKEN)
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--import-token")
        self.assertNotEqual(status, 0)
        self.assertNotIn("Paste portable token", output)

    def generate_in_terminal(self, *args, env=None, terminal_input=None):
        child, master = pty.fork()
        if child == 0:
            os.chdir(self.home)
            os.execvpe("bash", ["bash", str(COMMAND), *args], env or self.env)
        captured = bytearray()
        deadline = time.monotonic() + 15
        try:
            while time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], 0.1)
                if not ready:
                    continue
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if not data:
                    break
                captured.extend(data)
                if terminal_input is not None and b"Paste portable token (input hidden): " in captured:
                    os.write(master, terminal_input.encode())
                    terminal_input = None
            else:
                os.kill(child, signal.SIGKILL)
                self.fail("terminal command did not finish")
            _, status = os.waitpid(child, 0)
            return os.waitstatus_to_exitcode(status), captured.decode(errors="replace")
        finally:
            os.close(master)

    def test_token_generation_captures_secret_without_changing_local_login(self):
        self.run_command("add", "claudeAlpha")
        before = self.main.joinpath(".credentials.json").read_bytes()
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--token")
        self.assertEqual(status, 0, output)
        self.assertNotIn(FAKE_TOKEN, output)
        self.assertIn("[portable token hidden]", output)
        saved = self.profiles / "claudeAlpha/.portable-token"
        self.assertEqual(saved.read_text(), FAKE_TOKEN + "\n")
        self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o600)
        self.assertEqual(before, self.main.joinpath(".credentials.json").read_bytes())
        self.assertFalse(self.profiles.joinpath(".active").exists())
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--token")
        self.assertNotEqual(status, 0)
        self.assertEqual(saved.read_text(), FAKE_TOKEN + "\n")
        destination = self.base / "another-docker-token"
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--token", "--output", str(destination))
        self.assertEqual(status, 0, output)
        self.assertEqual(destination.read_text(), FAKE_TOKEN + "\n")

    def test_failed_generation_leaves_no_secret_file(self):
        self.run_command("add", "claudeAlpha")
        status, output = self.generate_in_terminal("auth", "claudeAlpha", "--token", env=self.env | {"FAKE_TOKEN_EXIT": "8"})
        self.assertNotEqual(status, 0)
        self.assertNotIn(FAKE_TOKEN, output)
        self.assertFalse(self.profiles.joinpath("claudeAlpha/.portable-token").exists())
        self.run_command("auth", "claudeAlpha", "--token", ok=False)


class TokenOutputTest(unittest.TestCase):
    def test_secret_redaction_handles_every_read_boundary(self):
        data = ("URL: https://example.test/auth\r\n\x1b[32m" + FAKE_TOKEN + "\x1b[0m\r\nDone\n").encode()
        for boundary in range(len(data) + 1):
            output = profile_token.TerminalOutput()
            visible = output.feed(data[:boundary]) + output.feed(data[boundary:])
            self.assertNotIn(FAKE_TOKEN, visible)
            self.assertNotIn("fixture_not_a_real_token", visible)
            self.assertIn("[portable token hidden]", visible)
            self.assertEqual(output.token(), FAKE_TOKEN)

    def test_ambiguous_or_missing_tokens_fail_closed(self):
        for text in ("no token", FAKE_TOKEN + "\n" + FAKE_TOKEN + "different"):
            output = profile_token.TerminalOutput()
            output.feed(text.encode())
            with self.assertRaises(ValueError):
                output.token()


if __name__ == "__main__":
    unittest.main()
