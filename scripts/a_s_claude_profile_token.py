#!/usr/bin/env python3
"""Capture setup-token through a terminal, or copy a saved portable token to a file or the clipboard."""

import codecs
import errno
import getpass
import os
from pathlib import Path
import pty
import re
import select
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import tty
import warnings
import fcntl


PREFIX = "sk-ant-oat01-"
TOKEN = re.compile(re.escape(PREFIX) + r"[A-Za-z0-9_-]{20,}")


class TerminalOutput:
    """Remove terminal escapes and hide tokens even when reads split them."""

    def __init__(self):
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.escape = ""
        self.pending = ""
        self.hiding = False
        self.transcript = []
        self.size = 0

    def feed(self, data):
        plain = []
        for char in self.decoder.decode(data):
            if self.escape == "esc":
                self.escape = {"[": "csi", "]": "osc"}.get(char, "")
            elif self.escape == "csi":
                if "@" <= char <= "~":
                    self.escape = ""
            elif self.escape == "osc":
                if char == "\a":
                    self.escape = ""
                elif char == "\x1b":
                    self.escape = "osc-end"
            elif self.escape == "osc-end":
                self.escape = "" if char == "\\" else "osc"
            elif char == "\x1b":
                self.escape = "esc"
            else:
                plain.append(char)
        text = "".join(plain)
        self.size += len(text)
        if self.size > 2 * 1024 * 1024:
            raise ValueError("setup-token produced too much output; no token saved")
        self.transcript.append(text)
        visible = []
        for char in text:
            if self.hiding:
                if char.isascii() and (char.isalnum() or char in "_-"):
                    continue
                self.hiding = False
            self.pending += char
            while self.pending and not PREFIX.startswith(self.pending):
                visible.append(self.pending[0])
                self.pending = self.pending[1:]
            if self.pending == PREFIX:
                visible.append("[portable token hidden]")
                self.pending = ""
                self.hiding = True
        return "".join(visible)

    def token(self):
        tokens = set(TOKEN.findall("".join(self.transcript)))
        if len(tokens) != 1:
            raise ValueError("could not identify one complete portable token; no token saved")
        return tokens.pop()


def save_token(destination, token):
    """Publish a complete mode-0600 file without replacing any existing path."""
    path = Path(destination).expanduser().absolute()
    if os.path.lexists(path):
        raise ValueError("output already exists; choose a new file (nothing replaced)")
    fd, temporary = tempfile.mkstemp(prefix=".claude-token-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(token + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        os.unlink(temporary)
    print(f"Portable token saved to {path} (mode 0600).")


def read_token(source):
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError("saved token must be a regular file private to its owner (mode 0600)")
        token = stream.read(8192).strip()
    if not TOKEN.fullmatch(token):
        raise ValueError("saved file is not a supported portable token")
    return token


def paste_token(destination):
    if os.path.lexists(Path(destination).expanduser()):
        raise ValueError("profile already has an imported token; nothing replaced")
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("paste the token yourself in an interactive terminal, or pass its private file")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = getpass.getpass("Paste portable token (input hidden): ").strip()
    if not TOKEN.fullmatch(token):
        raise ValueError("input is not a supported portable token; nothing saved")
    save_token(destination, token)


def copy_token(source):
    """Put a saved token on the system clipboard without showing it."""
    token = read_token(source)
    if sys.platform == "darwin":
        candidates = [["pbcopy"]]
    else:
        candidates = []
        if os.environ.get("WAYLAND_DISPLAY"):
            candidates.append(["wl-copy"])
        if os.environ.get("DISPLAY"):
            candidates += [["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    for command in candidates:
        if not shutil.which(command[0]):
            continue
        # The token goes in on stdin, so it never shows in a process listing. xclip and
        # wl-copy keep running to serve the clipboard, so their output is not captured.
        result = subprocess.run(command, input=token.encode(), stdout=subprocess.DEVNULL, check=False)
        if result.returncode != 0:
            raise ValueError(f"{command[0]} could not set the clipboard; nothing copied")
        print("Token copied to the clipboard.")
        return
    raise ValueError("no clipboard command found (pbcopy on macOS, wl-copy on Wayland, xclip or xsel on X11)")


def run_with_token(source, command):
    environment = os.environ.copy()
    environment["CLAUDE_CODE_OAUTH_TOKEN"] = read_token(source)
    os.execvpe(command[0], command, environment)


def generate(destination, command):
    path = Path(destination).expanduser().absolute()
    if os.path.lexists(path):
        raise ValueError("output already exists; choose --output with a new file")
    if not path.parent.is_dir():
        raise ValueError("output directory does not exist")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("run token generation yourself in an interactive terminal")

    output = TerminalOutput()
    original = termios.tcgetattr(sys.stdin.fileno())
    child, master = pty.fork()
    if child == 0:
        os.execvpe(command[0], command, os.environ)
    exited = False
    previous_term = signal.getsignal(signal.SIGTERM)

    def terminate(_signum, _frame):
        raise InterruptedError("token generation interrupted; no token saved")

    try:
        signal.signal(signal.SIGTERM, terminate)
        # A wide child terminal keeps Ink from splitting the token across lines.
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 1024, 0, 0))
        tty.setraw(sys.stdin.fileno())
        inputs = [master, sys.stdin.fileno()]
        while master in inputs:
            ready, _, _ = select.select(inputs, [], [])
            for fd in ready:
                if fd == master:
                    try:
                        data = os.read(master, 65536)
                    except OSError as error:
                        if error.errno != errno.EIO:
                            raise
                        data = b""
                    if not data:
                        inputs.remove(master)
                        break
                    sys.stdout.write(output.feed(data))
                    sys.stdout.flush()
                else:
                    data = os.read(fd, 4096)
                    if not data:
                        raise InterruptedError("terminal closed; no token saved")
                    os.write(master, data)
        _, status = os.waitpid(child, 0)
        exited = True
        if os.waitstatus_to_exitcode(status) != 0:
            raise ValueError("setup-token did not finish successfully; no token saved")
        token = output.token()
    finally:
        termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, original)
        signal.signal(signal.SIGTERM, previous_term)
        os.close(master)
        if not exited:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(child, 0)
    print()
    save_token(path, token)
    print("Local login unchanged. Transfer this file securely and use it only as a runtime secret.")


def main():
    try:
        if len(sys.argv) >= 4 and sys.argv[1] == "generate":
            generate(sys.argv[2], sys.argv[3:])
        elif len(sys.argv) == 4 and sys.argv[1] == "export":
            save_token(sys.argv[3], read_token(sys.argv[2]))
        elif len(sys.argv) == 3 and sys.argv[1] == "paste":
            paste_token(sys.argv[2])
        elif len(sys.argv) == 3 and sys.argv[1] == "copy":
            copy_token(sys.argv[2])
        elif len(sys.argv) >= 4 and sys.argv[1] == "run":
            run_with_token(sys.argv[2], sys.argv[3:])
        else:
            raise ValueError("expected generate <file> <command...>, export <source> <file>, paste <file>, copy <source>, or run <file> <command...>")
    except (OSError, ValueError, KeyboardInterrupt, EOFError, getpass.GetPassWarning) as error:
        # Errors contain paths or fixed messages, never token contents.
        message = "token generation interrupted; no token saved" if isinstance(error, KeyboardInterrupt) else str(error)
        print(f"claude-profile-token: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
