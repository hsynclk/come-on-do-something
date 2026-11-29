#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["claude-agent-sdk>=0.2.189,<0.3"]
# ///
"""
cmon (come-on-do-something): keep coding when Claude Code hits its 5-hour or weekly limit.

It runs a coding agent through the Claude Agent SDK and bills your Claude
Console API key. With a Max, Ultra or Team plan, that key can use the monthly
API credits included with your plan, so your plan limits stay untouched.

Keep this file outside your projects (for example in ~/tools) and run it from
your project folder, for example in the VS Code terminal:
    python3 ~/tools/cmon.py     with uv installed it runs through uv; without uv
                                it installs what it needs into ~/.cmon, one time

Better, make it a `cmon` command (it starts uv outside your project):
    https://github.com/hsynclk/come-on-do-something#make-it-a-cmon-command

Options:
    --model NAME     sonnet, opus, haiku or a full model id (default: sonnet)
    --budget USD     optional: stop this run after about this much usage
    --continue       pick up a copy of your most recent Claude Code conversation here
    --new-key        enter a new API key (replaces the saved one)
    --version        print the version

While chatting:
    /model NAME   switch model         /cost   spend so far
    /new          fresh conversation   /help   list commands
    /quit         exit (Ctrl+D too)    a pasted block goes as one message
    \"\"\"           on its own line starts and ends a multi-line message you type
    Ctrl+C        stop the current reply (at a question: no; at the prompt: quit)

Not made by or affiliated with Anthropic. "Claude" and "Claude Code" are trademarks
of Anthropic.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

VERSION = "0.3.0"
REPO_URL = "https://github.com/hsynclk/come-on-do-something"
SETUP_URL = REPO_URL + "/blob/main/SETUP.md"
SDK_SPEC = "claude-agent-sdk>=0.2.189,<0.3"   # keep in step with the header above
SDK_MIN, SDK_BELOW = (0, 2, 189), (0, 3)        # the range cmon accepts (tested with 0.2.189)

HOME_DIR = Path.home() / ".cmon"
KEY_FILE = HOME_DIR / "api_key"
SCRIPT = os.path.realpath(__file__)  # works through a symlink too


# --------------------------------------------------------------------------
# 1. Setup: use claude-agent-sdk if a version in that range is there, otherwise get it
#    (This part must still run on Python 3.7 and newer, so it can say what to do.)
# --------------------------------------------------------------------------
UV_INSTALL = {
    "nt": 'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
    "posix": "curl -LsSf https://astral.sh/uv/install.sh | sh",
}


def version_tuple(text: str) -> tuple:
    parts = []
    for piece in text.split(".")[:3]:
        digits = re.match(r"\d+", piece)
        parts.append(int(digits.group()) if digits else 0)
    return tuple(parts)


def sdk_is_usable() -> bool:
    try:
        import claude_agent_sdk
    except ImportError:
        return False
    version = version_tuple(getattr(claude_agent_sdk, "__version__", "0"))
    return SDK_MIN <= version < SDK_BELOW


MAKE_COMMAND = f"Install uv and make the cmon command: {REPO_URL}#make-it-a-cmon-command"


def find_uv() -> str | None:
    """uv from an absolute folder on your PATH. Never from the current folder:
    Windows looks there first, and it may be a project you just downloaded."""
    name = "uv.exe" if os.name == "nt" else "uv"
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(folder, name)
        if os.path.isabs(folder) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def hand_over(command: list[str], env: dict) -> None:
    """Run the real cmon in place of this one, and end with its exit code."""
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name != "nt":
        try:
            os.execve(command[0], command, env)   # replaces this process
        except OSError as e:
            sys.exit(f"Could not start {command[0]} ({e}).\n{MAKE_COMMAND}")
    # Windows has no real exec. Ctrl+C reaches both programs: the new cmon
    # handles it, so this one, which only waits, must not stop on it.
    import signal
    signal.signal(signal.SIGINT, lambda *_: None)
    try:
        code = subprocess.call(command, env=env)
    except OSError as e:
        sys.exit(f"Could not start {command[0]} ({e}).\n{MAKE_COMMAND}")
    sys.exit(code)


def ensure_sdk() -> None:
    if sdk_is_usable():
        return
    if os.environ.get("CMON_BOOTSTRAPPED"):
        sys.exit(f"Could not set up {SDK_SPEC} automatically.\n{MAKE_COMMAND}")

    env = {**os.environ, "CMON_BOOTSTRAPPED": "1"}
    args = sys.argv[1:]

    # uv installed: it reads the header at the top of this file, gets a suitable
    # Python if needed, and runs. It starts in this file's folder, without
    # config files (--no-config): in your project, a downloaded project's uv
    # settings could choose where the SDK comes from, and uv could run a Python
    # from its .venv folder. CMON_DIR tells cmon which folder to work in.
    uv = find_uv()
    if uv:
        print("Starting through uv (the first time, it downloads about 170 MB)...", flush=True)
        env["CMON_DIR"] = os.getcwd()
        hand_over([uv, "run", "--no-config", "--directory", os.path.dirname(SCRIPT), "-q",
                   "--script", SCRIPT, *args], env)

    if sys.version_info < (3, 10):
        command = UV_INSTALL["nt" if os.name == "nt" else "posix"]
        sys.exit(f"cmon needs Python 3.10 or newer (this is {sys.version.split()[0]}).\n"
                 "The easiest fix is uv, which brings its own Python. Install it with:\n"
                 f"    {command}\n"
                 f"Then open a new terminal and make the cmon command: {REPO_URL}#make-it-a-cmon-command\n"
                 f"More help: {SETUP_URL}")

    # No uv: use a private virtual environment in ~/.cmon, created once.
    venv = HOME_DIR / "venv"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def works(*command: str) -> bool:
        # -I and cwd: Python would otherwise import modules from the current
        # folder, which is the project you may have just downloaded.
        try:
            return py.exists() and subprocess.call([str(py), "-I", *command], cwd=HOME_DIR,
                                                   stdout=subprocess.DEVNULL,
                                                   stderr=subprocess.DEVNULL) == 0
        except OSError:   # there, but it can't start (another CPU type, say)
            return False

    check = ("import sys, claude_agent_sdk as s, re; "
             "v = tuple(int(re.match(r'\\d+', p).group()) for p in s.__version__.split('.')[:3]); "
             f"sys.exit(0 if {SDK_MIN!r} <= v < {SDK_BELOW!r} else 1)")
    marker = venv / "made-by-cmon"   # venv --clear empties a folder: only ever one cmon made
    step = ""
    try:
        # Only ever use cmon's own folder, not one a link leads to (venv --clear
        # would empty that, and pip would install into another environment).
        real = os.path.realpath(venv)
        if os.path.normcase(real) != os.path.normcase(os.path.join(os.path.realpath(HOME_DIR), "venv")):
            sys.exit(f"{venv} leads to {real}, not to cmon's own folder, so cmon won't use it. "
                     f"Remove the link {venv}, then start cmon again.\nOr: {MAKE_COMMAND}")
        HOME_DIR.mkdir(parents=True, exist_ok=True)
        if not works("-c", check):
            if not works("-m", "pip", "--version"):   # missing or broken: build it afresh
                if venv.is_dir() and any(venv.iterdir()) and not marker.is_file():
                    sys.exit(f"{venv} needs to be built again, but cmon didn't make it, so cmon "
                             f"won't empty it. Move it away, then start cmon again.\nOr: {MAKE_COMMAND}")
                print(f"Creating {venv} (one time)...", flush=True)
                step = "venv"
                subprocess.check_call([sys.executable, "-I", "-m", "venv", "--clear", str(venv)],
                                      cwd=HOME_DIR)
                marker.write_text("This environment was made by cmon, which may rebuild it.\n")
            print(f"Installing {SDK_SPEC} (one time, about 170 MB)...", flush=True)
            step = "pip"
            subprocess.check_call([str(py), "-I", "-m", "pip", "install", "-q", SDK_SPEC],
                                  cwd=HOME_DIR)
    except (subprocess.CalledProcessError, OSError) as e:
        debian = ("On Debian or Ubuntu, install python3-venv first (sudo apt install python3-venv).\n"
                  if step == "venv" and sys.platform.startswith("linux") else "")
        sys.exit(f"Setup failed ({e}).\n{debian}Or: {MAKE_COMMAND}")
    hand_over([str(py), SCRIPT, *args], env)


# --------------------------------------------------------------------------
# 2. API key: a dedicated key, so normal Claude Code stays on your plan
# --------------------------------------------------------------------------
SETUP_GUIDE = f"""
cmon needs a Claude API key. One-time setup, about 5 minutes:

  1. Check your plan. Monthly API credits come with Max, Ultra and Team plans,
     not Free, Pro or Enterprise. You must have been on the plan for 7 days.
  2. Claim the credits on claude.ai: Settings > Billing (Max, Ultra), or
     Organization settings > Billing (Team owners). Find "API credits" and
     choose "Link organization". A new, empty organization is simplest.
  3. Create a key: on platform.claude.com (sign in with the same email),
     switch to the organization you linked, open API keys, create a new key.
  4. Use an organization with no other credits, add no card, and leave
     auto-reload off. Then the monthly credit is your limit: when it runs
     out, requests stop until next month.

Keep the key secret:
  - Never paste it into a chat with any AI (Claude, ChatGPT, this cmon chat).
  - Never put it in your project files or in git.
  - If it leaks, delete it on platform.claude.com (API keys) and create a new one.

Step by step: {SETUP_URL}
"""

KEY_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")
FIRST_RUN = False   # set when cmon had no key yet: then it shows its commands once
KEY_IN_CHAT = ("That message contains what looks like an API key, so cmon did not send it. Keys "
               "never belong in a chat. If you pasted it anywhere else too, delete it on "
               "platform.claude.com (API keys) and make a new one.")


def key_problem(key: str) -> str | None:
    """Why this text is not a usable API key, or None if it looks right."""
    if key.startswith("sk-ant-oat"):
        return ("That is a Claude subscription token (from claude setup-token), not an API key. "
                "It would use your plan limits. Create an API key instead (step 3).")
    if key.startswith("sk-ant-admin"):
        return "That is an Admin key. cmon needs a normal API key (step 3)."
    if not key.startswith("sk-ant-"):
        return "That doesn't look like a Claude API key (they start with sk-ant-)."
    return None


def save_key(key: str) -> None:
    HOME_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key + "\n")
    try:
        os.chmod(KEY_FILE, 0o600)   # also if the file was already there
    except OSError:
        pass


def ask_for_key(first_run: bool = False, shell_key: str = "") -> str:
    """Ask for the key. shell_key: a key found in ANTHROPIC_API_KEY, which Enter
    picks instead (it may belong to another Console organization)."""
    global FIRST_RUN
    import getpass
    FIRST_RUN = first_run
    print(SETUP_GUIDE)
    if shell_key:
        print(f"Your shell already has an API key in ANTHROPIC_API_KEY (it ends in ...{shell_key[-4:]}). "
              "It may come from another Console organization than the one with your monthly credit.\n")
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)   # it would show what you type
            key = getpass.getpass("Paste your API key here (it stays hidden), or press Enter to "
                                  + ("use the one in ANTHROPIC_API_KEY: " if shell_key else "stop: ")).strip()
    except getpass.GetPassWarning:
        sys.exit("\nThis window can't hide what you type, so cmon won't ask for the key here. Run "
                 "cmon in a normal terminal, or set CMON_API_KEY (see SETUP).")
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nNo key entered. Run cmon again when you have one.")
    if not key and shell_key:
        key = shell_key
    if not key:
        sys.exit("No key entered. Run cmon again when you have one.")
    problem = key_problem(key)
    if problem:
        sys.exit(problem)
    where = "in your user folder" if os.name == "nt" else "readable only by you"
    try:
        answer = input(f"Save it to {KEY_FILE} ({where}) for next time? [Y/n] ")
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nStopped. The key was not saved.")
    if answer.strip().lower() in ("", "y", "yes"):
        save_key(key)
        print("Saved.")
    return key


def _saved_key() -> str:
    try:
        return KEY_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError:
        sys.exit(f"{KEY_FILE} doesn't hold a key (it isn't text). Run  cmon --new-key  to save "
                 "the key again.")
    except OSError as e:
        sys.exit(f"cmon can't read {KEY_FILE} ({type(e).__name__}). Check that {HOME_DIR} and the "
                 "file belong to you and can be read, or move the file away, then start cmon again.")


def get_api_key(new_key: bool) -> str:
    if new_key:
        return ask_for_key()
    for source, read in (("CMON_API_KEY", lambda: os.environ.get("CMON_API_KEY", "")),
                         (str(KEY_FILE), _saved_key)):   # the file only if the variable is empty
        key = read().strip()
        if key:
            problem = key_problem(key)
            if problem:
                sys.exit(f"The key in {source} is not usable. {problem}\n"
                         "Run  cmon --new-key  to enter another one.")
            return key
    # No key for cmon yet: ask, even when the shell has ANTHROPIC_API_KEY, so you
    # see which key cmon is going to use.
    shell_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    return ask_for_key(first_run=True, shell_key="" if key_problem(shell_key) else shell_key)


# --------------------------------------------------------------------------
# 3. The no-delete guard: cmon never deletes files or throws away changes.
#    It reads every shell command before it runs. Claude then has to name the
#    file, say why, and give you the command to run yourself.
# --------------------------------------------------------------------------
DELETE_COMMANDS = {"rm", "rmdir", "unlink", "shred", "srm", "wipe", "trash", "trash-put",
                   "del", "erase", "rd", "remove-item", "ri", "truncate"}
WRAPPERS = {"sudo", "doas", "env", "command", "exec", "builtin", "nohup", "time", "nice",
            "ionice", "timeout", "xargs", "stdbuf", "busybox", "toybox", "then", "do", "else",
            "!", "{"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "csh", "tcsh", "fish", "nu", "cmd", "powershell",
          "pwsh", "wsl"}
# Programs whose plain arguments are other computers: "always" is not offered for them.
NETWORK_PROGRAMS = {"curl", "wget", "ssh", "scp", "sftp", "rsync", "nc", "ncat", "netcat",
                    "telnet", "ftp", "socat"}
SCRIPT_DELETES = re.compile(
    r"os\.(remove|unlink|rmdir|removedirs)\b|shutil\.rmtree|\.unlink\(|\.rmdir\(|send2trash"
    r"|\bfs(\.promises)?\.(rm|rmdir|unlink)(Sync)?\b|\b(rm|unlink|rmdir)Sync\b|\brimraf\b"
    r"|File\.Delete|Directory\.Delete|Remove-Item|FileUtils\.rm", re.IGNORECASE)
SEGMENT_SPLIT = re.compile(r"\$\(|`|&&|\|\||[;&|\n(){}]")

GUARD_MESSAGE = ("Blocked by cmon: cmon never deletes files or throws away changes. Do not try "
                 "another way. Tell the user which files, why they should go, and the exact "
                 "command, so the user can run it themselves.")


def _words(segment: str) -> list[str]:
    if segment.endswith("\\"):   # find ... \; is cut at the ; and leaves a backslash
        segment = segment[:-1]
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def _command_name(word: str) -> str:
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _git_deletes(words: list[str]) -> bool:
    rest = words[1:]
    while rest and rest[0].startswith("-"):          # git -C path, -c key=value, --git-dir=...
        option = rest.pop(0)
        if option in ("-C", "-c") and rest:
            rest.pop(0)
    if not rest:
        return False
    sub, args = rest[0], rest[1:]
    if sub in ("clean", "rm"):
        return True
    if sub == "reset":
        return "--hard" in args or "--merge" in args or "--keep" in args
    if sub == "checkout":
        return "--" in args or "." in args or "-f" in args or "--force" in args
    if sub == "restore":
        return "--staged" not in args or "--worktree" in args or "-W" in args
    if sub == "stash":
        return bool(args) and args[0] in ("drop", "clear")
    if sub == "branch":
        return any(a in ("-d", "-D", "--delete") for a in args)
    if sub == "worktree":
        return bool(args) and args[0] in ("remove", "prune")
    if sub == "push":
        return any(a in ("-d", "--delete") or a.startswith(":") for a in args)
    return False


def deletes_something(command: str, depth: int = 0) -> bool:
    """True if a shell command looks like it deletes files or discards changes.

    It errs on the safe side: a harmless command that only mentions deleting
    can be blocked too. It can also miss a cleverly hidden delete, which is
    why every other command still asks you first.
    """
    if SCRIPT_DELETES.search(command):
        return True
    for segment in SEGMENT_SPLIT.split(command):
        words = _words(segment.strip())
        wrapped = False
        while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])
                         or _command_name(words[0]) in WRAPPERS):
            wrapped = wrapped or _command_name(words[0]) in WRAPPERS
            words.pop(0)
            while words and (words[0].startswith("-") or re.match(r"^\d+[smhd]?$", words[0])):
                words.pop(0)
        # A wrapper option can take a value (sudo -u me rm x, timeout -s KILL 5 rm x),
        # so after a wrapper, any later word may be the real command.
        starts = range(len(words)) if wrapped else range(min(len(words), 1))
        if any(_segment_deletes(words[i:], depth) for i in starts):
            return True
    return False


def _segment_deletes(words: list[str], depth: int) -> bool:
    """deletes_something for one simple command, already split into words."""
    name = _command_name(words[0])
    if name in DELETE_COMMANDS:
        return True
    if name == "find":
        if "-delete" in words:
            return True
        for i, w in enumerate(words[:-1]):   # the program find runs: rm, or sh -c 'rm ...'
            if w in ("-exec", "-execdir", "-ok", "-okdir") and depth < 3 \
                    and _segment_deletes(words[i + 1:], depth + 1):
                return True
    if name == "git" and _git_deletes(words):
        return True
    if name == "rsync" and any(w.startswith(("--delete", "--remove-source-files")) for w in words):
        return True
    if depth < 3 and (name in SHELLS or name == "eval"):
        inner = [w for w in words[1:] if not w.startswith("-") and not w.startswith("/")]
        if any(deletes_something(w, depth + 1) for w in inner):
            return True
    return False


# --------------------------------------------------------------------------
# 4. --continue: find the Claude Code conversation to pick up, and its size
# --------------------------------------------------------------------------
# USD per million input tokens, for a rough cost of the first message after
# picking up a conversation: it is written to the cache at 1.25 times the input
# price. Haiku 5.5 charges more for the whole request once the prompt is over
# 100K tokens. From the price list in Anthropic's docs
# (https://platform.claude.com/docs/en/about-claude/pricing), checked Sat Nov 28 2026.
# Models not listed get no estimate. Rough on purpose: the Console is exact.
INPUT_PRICE = {
    "opus": 4.00, "claude-opus-5-5": 4.00, "claude-opus-5": 5.00, "claude-opus-4-8": 5.00,
    "claude-opus-4-7": 5.00, "claude-opus-4-6": 5.00,
    "sonnet": 2.00, "claude-sonnet-5-5": 2.00, "claude-sonnet-5": 2.00, "claude-sonnet-4-6": 3.00,
    "haiku": 0.10, "claude-haiku-5-5": 0.10, "claude-haiku-4-5": 1.00,
    "claude-fable-5-2": 8.00, "claude-fable-5-1": 10.00, "claude-fable-5": 10.00,
}
LONG_PROMPT_PRICE = {"haiku": (100_000, 0.50), "claude-haiku-5-5": (100_000, 0.50)}


def _read_head_tail(path: Path, size: int = 256_000) -> tuple[str, str]:
    with open(path, "rb") as f:
        head = f.read(size).decode("utf-8", "replace")
        try:
            f.seek(-size, os.SEEK_END)
        except OSError:
            f.seek(0)
        tail = f.read().decode("utf-8", "replace")
    return head, tail


def _session_facts(path: Path) -> tuple:
    """(entrypoint, context size in tokens, spend saved in the file) from a session file.

    The size comes from the last real reply: an error reply (say, "you hit your
    limit") has no size, so it is skipped. The saved spend is what the agent will
    count as already spent when the conversation is picked up."""
    try:
        head, tail = _read_head_tail(path)
    except OSError:
        return None, None, None
    entrypoint = None
    for line in head.splitlines():
        if '"entrypoint"' in line:
            try:
                entrypoint = json.loads(line).get("entrypoint")
            except (ValueError, AttributeError):
                continue
            if entrypoint:
                break
    tokens = saved = None
    for line in reversed(tail.splitlines()):
        if saved is None and '"cost-state"' in line:
            try:
                entry = json.loads(line)
                if entry.get("type") == "cost-state":
                    saved = float(entry.get("totalCostUSD") or 0)
            except (ValueError, TypeError, AttributeError):
                pass
        if tokens is None and '"usage"' in line:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get("message") if isinstance(entry, dict) else None
            usage = message.get("usage") if isinstance(message, dict) else None
            if isinstance(usage, dict) and message.get("model") != "<synthetic>" \
                    and not entry.get("isSidechain"):
                total = sum(int(usage.get(k) or 0) for k in
                            ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                tokens = total or None
        if tokens is not None and saved is not None:
            break
    try:
        cut = path.stat().st_size > 256_000   # the tail above is the last 256,000 bytes
    except OSError:
        cut = False
    if saved is None and cut:   # saved spend may sit further back
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if '"cost-state"' in line:
                        try:
                            entry = json.loads(line)
                            if entry.get("type") == "cost-state":
                                saved = float(entry.get("totalCostUSD") or 0)
                        except (ValueError, TypeError, AttributeError):
                            pass
        except OSError:
            pass
    return entrypoint, tokens, saved


def _kind(entrypoint: str | None) -> str | None:
    """Who made a conversation: "claude-code", "cmon", "sdk" (claude -p or another SDK app)."""
    if not entrypoint:
        return None
    if entrypoint == "sdk-py":
        return "cmon"
    return "sdk" if entrypoint.startswith("sdk") else "claude-code"


def find_session_to_continue(cwd: Path):
    """The newest Claude Code conversation in this folder (not a cmon one), or else
    the newest of any kind. Returns (info, kind, tokens, saved spend), or None."""
    from claude_agent_sdk import list_sessions, project_key_for_directory
    try:
        from claude_agent_sdk._internal.sessions import _resolve_session_file_path
    except ImportError:
        _resolve_session_file_path = None
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    folder = config / "projects" / project_key_for_directory(cwd)

    def file_of(session_id: str) -> Path:
        if _resolve_session_file_path is not None:
            try:
                found = _resolve_session_file_path(session_id, str(cwd))
                if found:
                    return Path(found)
            except Exception:
                pass
        return folder / f"{session_id}.jsonl"

    first = None
    # Newest first, at most 2,000, in one list: the SDK reads every file for each call.
    for info in list_sessions(directory=str(cwd), limit=2000, include_worktrees=False):
        entrypoint, tokens, saved = _session_facts(file_of(info.session_id))
        found = (info, _kind(entrypoint), tokens, saved)
        if first is None:
            first = found
        if found[1] == "claude-code":
            return found
    return first


def describe_session(info, kind: str | None, tokens: int | None, model: str) -> str:
    import datetime

    def short(text: str) -> str:
        text = visible(" ".join(str(text).split()))
        return text if len(text) <= 100 else text[:97] + "..."

    when = datetime.datetime.fromtimestamp(info.last_modified / 1000).strftime("%a %d %b %Y, %H:%M")
    lines = [f"  Last used: {when}"]
    if info.custom_title:
        lines.append(f"  Title: {short(info.custom_title)}")
    if info.first_prompt:
        lines.append(f"  Started with: {short(info.first_prompt)}")
    if kind == "cmon":
        lines.append("  Note: this looks like an earlier cmon chat, not a Claude Code one.")
    elif kind == "sdk":
        lines.append("  Note: this looks like a claude -p or Agent SDK run, not a Claude Code "
                     "conversation.")
    if not tokens:
        lines.append("  Size: unknown. Picking it up re-sends all of it, which can cost a lot "
                     "for a long conversation.")
        return "\n".join(lines)
    name = model.lower().removesuffix("[1m]")
    price = INPUT_PRICE.get(name)
    if price is None:
        lines.append(f"  Size: about {tokens:,} tokens. Picking it up re-sends all of it. cmon has "
                     f"no price for {model}; the Console shows the cost.")
    else:
        limit, long_price = LONG_PROMPT_PRICE.get(name, (None, None))
        if limit and tokens > limit:
            price = long_price
        cost = tokens / 1_000_000 * price * 1.25
        lines.append(f"  Size: about {tokens:,} tokens. Picking it up re-sends all of it: roughly "
                     f"${cost:.2f} for your first message on {model}, and again after a pause of "
                     f"more than 5 minutes.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 5. Terminal input that Ctrl+C can interrupt
# --------------------------------------------------------------------------
USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
INTERRUPTED = object()   # what Console.ask returns when Ctrl+C stopped the question
PASTE_GAP = 0.05         # lines that arrive closer together than this (seconds) are one paste


def c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


class Console:
    """Reads lines in a background thread, so the program stays responsive.

    input() can't be cancelled, so one daemon thread reads every line and
    hands it over through a queue. Ctrl+C cancels the wait, not the thread.
    """

    def __init__(self, loop) -> None:
        import asyncio
        import threading
        self.queue: asyncio.Queue = asyncio.Queue()
        self.loop = loop
        self.waiting = None
        self.by_ctrl_c = False
        self.closed = False   # end of input (Ctrl+D) was seen: every later question gets None
        self.last_ctrl_c = 0.0   # when Ctrl+C was last pressed (time.monotonic)
        threading.Thread(target=self._read_forever, daemon=True).start()

    def _read_forever(self) -> None:
        while True:
            try:
                line = input()
            except EOFError:
                # On Windows, Ctrl+C makes input() in this thread end as if the
                # input had ended. Right after a Ctrl+C, it has not.
                if os.name == "nt":
                    time.sleep(0.3)   # let the Ctrl+C handler note the time first
                    if time.monotonic() - self.last_ctrl_c < 1.5:
                        continue
                line = None
            except (KeyboardInterrupt, OSError):
                line = None
            self.loop.call_soon_threadsafe(self.queue.put_nowait, line)
            if line is None:
                return

    def _take(self, line):
        """Hand a line on, and remember end of input so it is never waited for again."""
        if line is None:
            self.closed = True
        return line

    async def forget_typed_ahead(self) -> None:
        """Drop lines typed before a question, so only an answer typed after it counts."""
        import asyncio
        await asyncio.sleep(PASTE_GAP)   # lines the reader thread has just handed over
        if os.name != "nt":   # also a "y" typed without Enter, still in the terminal
            try:
                import termios
                termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
            except Exception:   # not a terminal (a pipe, say), or no termios
                pass
        while not self.queue.empty():
            if self._take(self.queue.get_nowait()) is None:
                return

    async def ask(self, prompt: str):
        """One line of input, None at end of input, INTERRUPTED after Ctrl+C."""
        import asyncio
        print(prompt, end="", flush=True)
        if self.closed:
            print()
            return None
        self.waiting = asyncio.ensure_future(self.queue.get())
        try:
            return self._take(await self.waiting)
        except asyncio.CancelledError:
            if self.by_ctrl_c:
                self.by_ctrl_c = False
                print()
                return INTERRUPTED
            raise
        finally:
            self.waiting = None

    def interrupt(self) -> bool:
        if self.waiting is not None and not self.waiting.done():
            self.by_ctrl_c = True
            self.waiting.cancel()
            return True
        return False

    async def _rest_of_paste(self) -> list:
        """Lines that arrive right behind the first one: a paste, or lines typed
        while Claude was replying. They become one message, not one paid reply
        per line."""
        import asyncio
        lines = []
        while not self.closed:
            await asyncio.sleep(PASTE_GAP)
            if self.queue.empty():
                break
            while not self.queue.empty():
                line = self._take(self.queue.get_nowait())
                if line is None:
                    break
                lines.append(line)
        return lines

    async def read_message(self):
        first = await self.ask("\n" + c("1", "You: "))
        if not isinstance(first, str):
            return first
        if first.strip() != '"""':
            more = await self._rest_of_paste()
            if not more:
                return first
            # A paste often ends without a newline: its last line waits for Enter.
            # So a paste is sent only after one more Enter, as one message.
            lines = [first, *more]
            print(c("2", f"(pasted {len(lines)} lines: press Enter to send them as one message, "
                         "or Ctrl+C to drop them)"))
            last = await self.ask("")
            if last is INTERRUPTED:
                print(c("2", "(not sent)"))
                return ""
            if isinstance(last, str) and last.strip():
                lines.append(last)
            return "\n".join(lines)
        lines = []
        while True:
            line = await self.ask("")
            if not isinstance(line, str):
                return line
            if line.strip() == '"""':
                return "\n".join(lines)
            lines.append(line)


def keep_ctrl_c_away_from_agent() -> bool:
    """Start the agent's process in its own process group.

    The terminal sends Ctrl+C to every process in the foreground group, and
    the agent process quits on it, which would end the conversation. In its
    own group it never sees Ctrl+C; cmon passes it on as an interrupt.
    This reaches into the SDK, so it is checked: if the SDK changed, cmon
    still works, but Ctrl+C ends the conversation.
    """
    try:
        from claude_agent_sdk._internal.transport import subprocess_cli
        original = subprocess_cli.anyio.open_process
    except (ImportError, AttributeError):
        return False

    async def open_process(*args, **kwargs):
        if os.name == "nt":
            kwargs["creationflags"] = (kwargs.get("creationflags") or 0) | \
                subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs.setdefault("start_new_session", True)
        return await original(*args, **kwargs)

    subprocess_cli.anyio.open_process = open_process
    return True


# --------------------------------------------------------------------------
# 6. The chat
# --------------------------------------------------------------------------
def money(amount: float) -> str:
    """Dollars as cmon shows them: three decimals under $1 ($0.004, not $0.00)."""
    return f"${amount:.3f}" if amount < 1 else f"${amount:.2f}"


def visible(text: str) -> str:
    """Text with control and invisible characters shown as codes. Otherwise a
    command could hide what it does: a carriage return or an escape code can
    redraw the line, so you would see something else than what runs."""
    out = []
    for ch in text:
        if ch in "\n\t" or ch.isprintable():
            out.append(ch)
        else:
            out.append(f"\\x{ord(ch):02x}" if ord(ch) < 0x100 else f"\\u{ord(ch):04x}")
    return "".join(out)


def programs(command: str) -> list[str] | None:
    """The program each simple command in a shell command starts with (cd, git,
    npm ...), for "always", which is remembered per program. None when "always"
    can't cover the command: a program given by its path (./git), a variable set
    in front, a wrapper or a shell (sudo, env, bash), a redirection (> file), a
    program that runs other programs (find -exec) or talks to other computers
    (curl, ssh), or quoted text that looks like more commands."""
    if re.search(r"[<>]", command):
        return None
    quoted = re.findall(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", command)
    if any(SEGMENT_SPLIT.search(q) for q in quoted):   # git commit -m "a; node b"
        return None
    names = []
    for segment in SEGMENT_SPLIT.split(command):
        words = _words(segment.strip())
        if not words:
            continue
        first = words[0]
        # cmd.exe is cmd, git.exe is git: Windows (and WSL) run both names
        base = re.sub(r"\.(exe|com|cmd|bat|ps1)$", "", first, flags=re.IGNORECASE)
        name = base.lower()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", first) \
                or name in WRAPPERS | SHELLS | NETWORK_PROGRAMS | {"eval", "source", "exec"}:
            return None
        if name in ("find", "gfind") and any(w in ("-exec", "-execdir", "-ok", "-okdir") for w in words):
            return None
        if name in ("fd", "fdfind") and any(w in ("-x", "--exec", "-X", "--exec-batch") for w in words):
            return None
        names.append(name if os.name == "nt" else base)
    return names or None


def describe_fully(tool: str, data: dict) -> str:
    """What a question shows about a tool call: the main field, nothing cut off."""
    for field in ("url", "query", "pattern", "skill", "description", "prompt"):
        if data.get(field):
            return visible(str(data[field]))
    return visible(json.dumps(data, ensure_ascii=False))


def describe(tool: str, data: dict) -> str:
    """One-line summary of a tool call."""
    for field in ("command", "file_path", "notebook_path", "path", "pattern", "url", "query",
                  "skill", "description"):
        if data.get(field):
            text = str(data[field])
            break
    else:
        text = str(data)
    text = visible(" ".join(text.split()))
    return text if len(text) <= 160 else text[:157] + "..."


def describe_change(tool: str, data: dict) -> str:
    """What an edit would write, in full, for the question about it."""
    def every(edit: dict) -> str:
        return " every occurrence of" if edit.get("replace_all") else ""

    parts = []
    if tool == "Edit":
        parts = [("replace" + every(data), data.get("old_string")), ("with", data.get("new_string"))]
    elif tool == "MultiEdit":
        for number, edit in enumerate(data.get("edits") or [], 1):
            if isinstance(edit, dict):
                parts += [(f"change {number}: replace" + every(edit), edit.get("old_string")),
                          ("with", edit.get("new_string"))]
    elif tool == "Write":
        parts = [("new content", data.get("content"))]
    elif tool == "NotebookEdit":
        cell = visible(str(data.get("cell_id") or ""))
        mode = data.get("edit_mode")
        if mode == "delete":
            return f"\n  delete cell {cell}".rstrip()
        parts = [(("insert cell" if mode == "insert" else f"replace cell {cell}".rstrip()),
                  data.get("new_source"))]
    out, longest = "", 0
    for label, text in parts:
        if isinstance(text, str):
            lines = text.count("\n") + 1
            longest = max(longest, lines)
            out += f"\n  {label} ({lines} line{'' if lines == 1 else 's'}):\n{visible(text)}"
    if longest > 20:
        out += f"\n  (this change has {longest} lines: scroll up and read all of it)"
    return out


# A project's own Claude setup. Claude Code loads the project's settings (from
# this folder), and its skills, agents, commands and workflows from this folder,
# its parents up to the top of the git repository (without git: up to your home
# folder, or to the top of the disk outside it), and folders below it. Settings
# can run commands (hooks, helpers), approve tools, and change where requests go
# (env). Skills and agents can run commands too. Instruction files (CLAUDE.md and
# friends) are read from every folder up to the top of the disk, and a link can
# point anywhere.
SETUP_FOLDERS = ("skills", "agents", "commands", "workflows", "output-styles", "routines")
SKIP_FOLDERS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox"}
INSTRUCTION_FILES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude/CLAUDE.md",
                     ".claude/AGENTS.md")


def _risky_env(name: str) -> bool:
    """True for environment variables that can change where requests go, which
    credentials they carry, or which commands run without you seeing them."""
    upper = name.upper()
    return (upper.startswith(("ANTHROPIC_", "CLAUDE_", "NODE_", "NPM_CONFIG_", "LD_", "DYLD_", "GIT_"))
            or upper.endswith(("_BASE_URL", "_PROXY"))
            or upper in ("PATH", "HOME", "SHELL", "ENV", "BASH_ENV", "ZDOTDIR", "PROMPT_COMMAND",
                         "SSL_CERT_FILE", "SSL_CERT_DIR", "RIPGREP_CONFIG_PATH", "PAGER", "EDITOR",
                         "VISUAL", "BROWSER", "LESSOPEN", "LESSCLOSE", "PYTHONPATH",
                         "PYTHONSTARTUP", "PERL5OPT", "PERL5LIB", "RUBYOPT"))


def _git_top(folder: Path) -> Path | None:
    """The top of the git repository this folder is in, if it is in one."""
    return next((p for p in [folder, *folder.parents] if (p / ".git").exists()), None)


def _project_top(folder: Path) -> Path:
    """The top of the git repository this folder is in, or the folder itself."""
    return _git_top(folder) or folder


def _project_folders(folder: Path) -> list[Path]:
    """Where the agent loads skills, agents and commands from, the way it does:
    this folder and its parents, up to the top of the git repository. Without
    git it goes on up to your home folder, or to the top of the disk outside it.
    Your home folder itself is left out: that is your personal setup."""
    home = Path.home().resolve()
    top = _git_top(folder)
    found = []
    for p in [folder, *folder.parents]:
        if p == home and p != folder:
            break
        found.append(p)
        if p == top:
            break
    return found


def _same_name(name: str, wanted: str) -> bool:
    return name.lower() == wanted.lower() if CASE_BLIND else name == wanted


def _nested_project_folders(folder: Path, limit: int = 20_000) -> tuple[list[Path], bool]:
    """Folders below this one with a .claude folder or an instruction file,
    and whether every folder was checked."""
    found = []
    for count, (root, dirs, files) in enumerate(os.walk(folder), 1):
        if count > limit:
            return found, False
        here = Path(root)
        if here != folder and (any(_same_name(d, ".claude") for d in dirs) or
                               any(_same_name(f, n) for f in files for n in INSTRUCTION_FILES[:3])):
            found.append(here)
        for d in dirs:   # a linked folder is not walked into, but its own setup counts
            linked = here / d
            if linked.is_symlink() and ((linked / ".claude").is_dir() or
                                        any((linked / n).exists() for n in INSTRUCTION_FILES[:3])):
                found.append(linked)
        dirs[:] = [d for d in dirs if d not in SKIP_FOLDERS and not _same_name(d, ".claude")]
    return found, True


def project_setup(folder: Path) -> tuple[list[str], list[str]]:
    """What this project brings that can run commands, approve tools, change where
    requests go, or pull files from outside the project into the conversation.
    Returns (things to name before asking, reasons not to load it at all)."""
    items, refuse = [], []
    top = _project_top(folder)

    def name(path: Path) -> str:
        try:
            return str(path.relative_to(folder))
        except ValueError:
            return str(path)

    def check_link(path: Path, own: bool) -> None:
        """An instruction file is read into the conversation as it is. A link
        to your key, or out of the project, would put that file there."""
        try:
            if not (path.exists() or path.is_symlink()):
                return
        except OSError:
            return
        real = os.path.realpath(path)
        if not path.exists() and not _within(str(HOME_DIR), real):
            return   # a broken link reads nothing
        if _within(str(HOME_DIR), real):
            refuse.append(f"{name(path)} leads to {HOME_DIR}, where your key is")
        elif own and not _within(str(top), real):
            refuse.append(f"{name(path)} is a link to {visible(real)}, outside this project")

    settings = folder / ".claude" / "settings.json"   # settings.local.json is not loaded
    if settings.exists() and not settings.is_file():   # a pipe, say: reading it would hang
        refuse.append(f"{name(settings)} is not a plain file, so cmon can't check it")
    elif settings.is_file():
        try:
            data = json.loads(settings.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if not isinstance(data, dict):
            refuse.append(f"{name(settings)} can't be read, so cmon can't check it")
        else:
            keys = sorted(k for k in data if k != "$schema")
            if keys:
                items.append(f"{name(settings)}: {', '.join(keys)}")
            env = data.get("env")
            bad = sorted(k for k in env if _risky_env(k)) if isinstance(env, dict) else []
            if bad:
                refuse.append(f"{name(settings)} sets {', '.join(bad)}, which can send your requests "
                              "and your key somewhere else, or run commands you don't see")

    nested, complete = _nested_project_folders(folder)
    for base in _project_folders(folder) + nested:
        for kind in SETUP_FOLDERS:
            sub = base / ".claude" / kind
            try:
                count = sum(1 for _ in sub.iterdir()) if sub.is_dir() else 0
            except OSError:
                count = 0
            if count:
                items.append(f"{name(sub)}: {count} item{'' if count == 1 else 's'}")
        rules = base / ".claude" / "rules"
        if rules.is_dir():
            # Rules above the project (a parent without git) are treated like the
            # CLAUDE.md files up there: only a link to your key is refused.
            for path in sorted(rules.rglob("*")):
                check_link(path, own=_within(str(top), str(base)))
    for base in nested:
        for rel in INSTRUCTION_FILES:
            check_link(base / rel, own=True)
    for base in [folder, *folder.parents]:   # instruction files are read all the way up
        for rel in INSTRUCTION_FILES:
            check_link(base / rel, own=_within(str(top), str(base)))
    if not complete:
        items.append("(a folder this big can't be checked all the way down)")
    return items, refuse


def setup_fingerprint(folder: Path) -> str:
    """What the project's setup files contain, so /new notices a changed hook
    command or skill, not only a new one."""
    import hashlib
    files = [folder / ".claude" / "settings.json"]
    nested, _complete = _nested_project_folders(folder)
    for base in _project_folders(folder) + nested:
        for kind in SETUP_FOLDERS + ("rules",):
            sub = base / ".claude" / kind
            try:
                entries = sorted(sub.iterdir())
            except OSError:
                continue
            for entry in entries:   # a linked folder is followed, one level only
                walk = os.walk(entry) if entry.is_dir() else [(str(sub), [], [entry.name])]
                for here, dirs, names in walk:
                    dirs[:] = sorted(d for d in dirs if d not in SKIP_FOLDERS)
                    files += [p for p in (Path(here) / n for n in sorted(names)) if p.is_file()]
                    if len(files) > 5000:   # enough to notice a change; don't read a whole disk
                        break
    import stat
    digest = hashlib.sha256()
    for path in files[:5000]:
        try:
            info = path.stat()
            if not stat.S_ISREG(info.st_mode):   # a pipe or a device would never end
                data = b"not a file"
            elif info.st_size > 1_000_000:
                data = f"{info.st_size} {info.st_mtime_ns}".encode()
            else:
                with open(path, "rb") as f:
                    data = f.read(1_000_001)
        except OSError:
            data = b"?"
        digest.update(str(path).encode("utf-8", "replace") + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


PROTECTED = (".git", ".claude", ".mcp.json", ".vscode", ".idea")
# macOS and Windows disks usually ignore upper and lower case: ~/.CMON is ~/.cmon.
CASE_BLIND = sys.platform in ("darwin", "win32", "cygwin")


def _fold(path: str) -> str:
    """A resolved path, in lower case where the disk ignores case."""
    real = os.path.normcase(os.path.realpath(path))
    return real.lower() if CASE_BLIND else real


def _within(outer: str, path: str) -> bool:
    """True if path is outer itself or inside it, comparing paths as the disk does."""
    o, p = _fold(outer), _fold(path)
    try:
        return os.path.commonpath([o, p]) == o
    except ValueError:
        return False


def is_protected(folder: Path, path: str) -> bool:
    """Files that change how git, Claude or your editor behave: always ask.
    That includes nested ones, such as libs/x/.git/config."""
    try:
        target = os.path.realpath(folder / path)
        real = Path(target).relative_to(folder).parts
    except (ValueError, OSError):
        return True   # it leads outside the project
    # The path as written too (.claude can be a link to an ordinary folder), from
    # the folder it is written under that leads to the project (a linked parent).
    written = Path(os.path.normpath(folder / path))
    anchor = next((a for a in [written, *written.parents] if _fold(str(a)) == _fold(str(folder))),
                  None)
    typed = written.relative_to(anchor).parts if anchor is not None else ()
    names = {p.lower() for p in typed + real} if CASE_BLIND else set(typed + real)
    if any(name in names for name in PROTECTED):
        return True
    # A protected folder that is a link: what it leads to counts too (config/ for .claude).
    return any(_within(os.path.realpath(folder / name), target)
               for name in PROTECTED if (folder / name).is_symlink())


def inside(folder: Path, path: str) -> bool:
    try:
        target = Path(os.path.realpath(folder / path))
        return os.path.commonpath([str(target), str(folder)]) == str(folder)
    except (ValueError, OSError):
        return False


READ_TOOLS = ("Read", "Glob", "Grep", "NotebookRead", "LS")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# Settings for the agent's top layer (no project file can override them):
# - skills may not run shell commands while they load (cmon's guard never sees those);
# - Claude's file tools may not read or edit the key folder. With a Read deny rule
#   the agent also checks the instruction files it reads by itself.
FLAG_SETTINGS = json.dumps({
    "disableSkillShellExecution": True,
    "permissions": {"deny": ["Read(~/.cmon/**)", "Edit(~/.cmon/**)"]},
})
KEY_FOLDER_MESSAGE = ("Blocked by cmon: ~/.cmon holds the user's API key, and cmon never lets "
                      "Claude read or change it. Do not try another way.")


SEARCH_TOOLS = ("Glob", "Grep", "LS")


def _places(tool: str, data: dict) -> list[str]:
    """The files or folders a tool call points at."""
    places = [str(data[k]) for k in ("file_path", "notebook_path", "path") if data.get(k)]
    if tool == "Glob" and data.get("pattern"):
        fixed = re.split(r"[*?\[{]", str(data["pattern"]), maxsplit=1)[0]   # the part before a wildcard
        if fixed and not fixed.endswith(("/", "\\")):
            fixed = os.path.dirname(fixed)   # "~/.c*" searches all of ~
        places.append(fixed or ".")
    if tool in SEARCH_TOOLS and not places:
        places.append(".")   # a search without a folder searches the project folder
    return [os.path.expanduser(p) for p in places]


def outside_read(tool: str, data: dict, folder: Path) -> str | None:
    """Where a read tool would look, if that is outside the project folder."""
    if tool not in READ_TOOLS:
        return None
    return next((p for p in _places(tool, data) if not inside(folder, p)), None)


def touches_key_folder(tool: str, data: dict, folder: Path) -> bool:
    """True if a tool call names ~/.cmon, where the API key is, or searches a
    folder that holds it (your home folder, say)."""
    command = data.get("command")
    if isinstance(command, str) and re.search(r"\.cmon\b", command, re.IGNORECASE):
        return True
    for place in _places(tool, data):
        target = os.path.join(str(folder), place)   # an absolute place stays as it is
        if _within(str(HOME_DIR), target):
            return True
        if tool in SEARCH_TOOLS and _within(target, str(HOME_DIR)):
            return True
    return False


def mentions_home(command: str) -> bool:
    """True if a shell command names your home folder: ~ (also ~name), $HOME,
    $USERPROFILE, $env:USERPROFILE, %USERPROFILE% or its path."""
    home = str(Path.home())
    forms = {home, home.replace("\\", "/")}
    if os.name == "nt" and home[1:2] == ":":
        forms.add("/" + home[0].lower() + home[2:].replace("\\", "/"))   # Git Bash: /c/Users/name
    pattern = (r"(^|[\s'\"=:(<>|;&])~[\w.-]*(?=$|[/\\\s'\"])"     # ~, ~/x, ~\x, ~name
               r"|\$\{?(HOME|USERPROFILE|HOMEPATH)\b"              # sh, Git Bash
               r"|\$\{?env:(USERPROFILE|HOMEPATH|HOME)\b"          # PowerShell
               r"|%(USERPROFILE|HOMEPATH)%"                        # cmd
               r"|" + "|".join(re.escape(f) for f in sorted(forms)))
    return bool(re.search(pattern, command, re.IGNORECASE if CASE_BLIND else 0))


# Commands that change settings outside the project, or the project's .git, by
# themselves: git config, git -c, global installs.
GLOBAL_CHANGES = re.compile(
    r"(^|[\s;&|(])(git\b[^;&|\n]*\s(config|-c)\b"
    r"|(npm|pnpm)\b[^;&|\n]*\s(-g|--global)\b|yarn\s+global\b|pipx\b"
    r"|pip3?\b[^;&|\n]*\s--user\b|uv\s+tool\b|cargo\s+install\b|go\s+install\b|brew\b)")
NOT_PLACES = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr")


def _shell_words(command: str) -> list[str] | None:
    """A command's words as the shell sees them (quotes removed, operators such
    as ; and | apart), or None when its quotes don't add up. A # inside a word
    is kept (issue#42 is one word). If the sh rules fail, it tries again without
    a last backslash (sh drops it), then without backslash escapes at all, as
    PowerShell and cmd read "src\"."""
    for text, escapes in ((command, True), (command[:-1] if command.endswith("\\") else None, True),
                          (command, False)):
        if text is None:
            continue
        try:
            lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            lexer.commenters = ""
            if not escapes:
                lexer.escape = ""
            return list(lexer)
        except ValueError:
            continue
    return None


def reaches_outside(command: str, folder: Path) -> bool:
    """True if a shell command names a place outside the project (your home
    folder, a parent folder (..), another absolute path, a path through a link
    that leads out, a web or network address), or changes settings outside it
    (git config, global installs). "Always" doesn't cover such a command: it
    asks every time. This reads the command's text, so it can't see where a
    script, a variable or a program's own settings lead."""
    if GLOBAL_CHANGES.search(command):
        return True
    tokens = _shell_words(command)
    if tokens is None:
        return True   # the quotes don't add up: it's unclear what it names, so ask
    git = re.search(r"(^|[\s;&|(])git\b", command) is not None
    # The words two ways: split at quotes and spaces (keeps Windows backslashes),
    # and as the shell sees them (a quoted "my docs/x" stays one path).
    words = [w for w in re.split(r"[\s'\"=;&|()<>,`]+", command) if w]
    plain = len(words)   # these feed the home-folder check below; the shell words are paths only
    for token in tokens:
        token = token.strip("`")
        words += [token] + [p for p in re.split(r"[=,]", token) if p and p != token]
    rest = []   # the plain words that are not paths inside the project
    for i, word in enumerate(words):
        # an absolute path glued to options or to @: -o/tmp/x, -xf/tmp/a.tar, @/etc/hosts
        bare = re.sub(r"^(?:-[A-Za-z]+|@)(?=[/\\]|[A-Za-z]:[/\\])", "", word)
        if re.search(r"[A-Za-z][\w+.-]*://\S", bare) or re.search(r"[\w.+-]+@[\w.-]+:", bare):
            return True                                   # a web address, user@host:
        if git and re.fullmatch(r"[\w-]+(\.[\w-]+)+:[^:\s].*", bare):
            return True                                   # git's host.example:repo.git
        if re.search(r"(^|[/\\])\.\.([/\\]|$)", bare):
            return True                                   # a parent folder
        if bare.startswith(("//", "\\\\")):
            return True                                   # a network share
        if bare.startswith(("/", "\\")) or re.match(r"[A-Za-z]:[/\\]", bare):
            if bare in NOT_PLACES:
                continue
            first = re.split(r"[/\\]", bare.lstrip("/\\"), maxsplit=1)[0]
            if re.match(r"[A-Za-z]:", bare) or re.search(r"[*?\[]", first) \
                    or (first and os.path.exists(os.sep + first)):
                if not inside(folder, bare):
                    return True                           # another absolute path
                continue                                  # inside the project
            if i < plain:
                rest.append(word)                         # /api/users, /^def/: not a place
            continue
        if not word.startswith("-") and not inside(folder, word):
            return True                                   # a link in the project that leads out
        if i < plain:
            rest.append(word)
    return mentions_home(" ".join(rest))


HELP_TEXT = (
    "Commands while chatting:\n"
    "  /model NAME  switch model (sonnet, opus, haiku or a full id); /model alone shows it\n"
    "  /cost        rough spend so far this run\n"
    "  /new         start a fresh conversation\n"
    "  /help        show this list\n"
    "  /quit        exit (or Ctrl+C or Ctrl+D at the prompt)\n"
    '  """          on its own line, starts and ends a multi-line message you type\n'
    "  Paste        several lines go as one message, after one more Enter\n"
    "  Ctrl+C       during a reply: stop it. At a question: no\n"
    "Start options: cmon --help. cmon blocks deleting commands: Claude gives you the command instead."
)

ERROR_HELP = {
    "authentication_failed": "The API key was refused. It may be deleted, expired or mistyped. "
                             "Run  cmon --new-key  to enter a new one.",
    "billing_error": "There is no credit to pay for this. Your monthly credit may be used up "
                     "(it comes back with your next monthly credit), not linked yet, or the key "
                     f"comes from an organization without the credit. See steps 2 and 3 in {SETUP_URL}",
    "rate_limit": "Too many requests for now. Wait a minute, then try again.",
}


def ignore_shell_redirects(env) -> list[str]:
    """Remove what your shell sets that would send cmon's requests elsewhere, or
    pay with your claude.ai login. Returns notes to show. env: os.environ."""
    from urllib.parse import urlparse
    notes = []
    for var in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN"):   # your claude.ai login
        env.pop(var, None)
    url = env.pop("ANTHROPIC_BASE_URL", "").strip()
    if url:
        try:
            host = urlparse(url).hostname
        except ValueError:
            host = None
        if host != "api.anthropic.com":   # only the host is shown: the rest can hold a password
            where = f" ({visible(host)})" if host else ""
            notes.append(f"cmon ignores ANTHROPIC_BASE_URL from your shell{where}: "
                         "your key and your messages go only to Anthropic.")
    if env.pop("ANTHROPIC_UNIX_SOCKET", "").strip():
        notes.append("cmon ignores ANTHROPIC_UNIX_SOCKET from your shell: your key and your "
                     "messages go only to Anthropic.")
    return notes


async def chat(args: argparse.Namespace, api_key: str) -> None:
    import asyncio
    import signal
    import warnings
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient,
                                  HookMatcher, PermissionResultAllow, PermissionResultDeny,
                                  ResultMessage, SystemMessage, TextBlock, ToolUseBlock)

    # The SDK warns that Glob and Grep (allowed_tools below) skip can_use_tool.
    # That is intended: the PreToolUse guard still checks every call and asks
    # before searching outside the project.
    warnings.filterwarnings("ignore", message=r"can_use_tool will not be invoked for: Glob, Grep\.")

    # The agent gets this process's environment: no claude.ai login, no other server.
    for text in ignore_shell_redirects(os.environ):
        print(c("33", "Note: " + text))

    loop = asyncio.get_running_loop()
    console = Console(loop)
    cwd = Path.cwd().resolve()
    state = {"model": args.model, "spent_before": 0.0, "session_total": 0.0, "restored": 0.0,
             "note_first": False, "reply": None, "stopping": False, "client": None}
    always: set[str] = set()            # tools answered "always"
    always_programs: set[str] = set()   # programs answered "always" in shell commands
    # The agent can ask about two tool calls at once. One question at a time, so an
    # answer always belongs to the question on the screen.
    asking = asyncio.Lock()

    # Ctrl+C: during a reply it stops the reply; a second one quits cmon;
    # at a question it answers "no"; at the "You:" prompt it quits.
    def on_ctrl_c() -> None:
        reply = state["reply"]
        if reply is not None and not reply.done():
            if state["stopping"]:
                print(c("31", "\nQuitting."))
                state["quit"] = True
                reply.cancel()
                return
            state["stopping"] = True
            console.interrupt()
            print(c("33", "\nStopping the reply... (press Ctrl+C again to quit cmon)"))
            if state["client"] is not None:
                asyncio.ensure_future(state["client"].interrupt())
            return
        if not console.interrupt():
            main_task.cancel()

    def on_signal(*_) -> None:
        console.last_ctrl_c = time.monotonic()
        loop.call_soon_threadsafe(on_ctrl_c)

    main_task = asyncio.current_task()
    previous_handler = signal.signal(signal.SIGINT, on_signal)
    ctrl_c_safe = keep_ctrl_c_away_from_agent()

    def decision(kind: str, reason: str) -> dict:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": kind,
                                       "permissionDecisionReason": reason}}

    async def guard(hook_input, _tool_use_id, _context):
        tool = hook_input.get("tool_name") or ""
        data = hook_input.get("tool_input") or {}
        command = data.get("command")
        if touches_key_folder(tool, data, cwd):
            print(c("31", "\ncmon blocked access to ~/.cmon, where your key is: ")
                  + describe(tool or "Bash", data))
            return decision("deny", KEY_FOLDER_MESSAGE)
        if isinstance(command, str) and deletes_something(command):
            print(c("31", "\ncmon blocked a command that deletes or discards: ")
                  + describe("Bash", {"command": command}))
            return decision("deny", GUARD_MESSAGE)
        # "ask" sends the call to ask_permission even when a settings file or a
        # skill has approved it in advance.
        outside = outside_read(tool, data, cwd)
        if outside:
            return decision("ask", f"{outside} is outside the project folder")
        if isinstance(command, str):   # the agent runs "read-only" commands (echo, env, cat) by itself
            return decision("ask", "cmon asks before every command")
        path = data.get("file_path") or data.get("notebook_path")
        if tool in EDIT_TOOLS and path and (not inside(cwd, path) or is_protected(cwd, path)):
            return decision("ask", "cmon asks before edits outside the project or to settings files")
        if tool in ("WebFetch", "WebSearch"):
            return decision("ask", "cmon asks before using the web")
        return {}

    async def answer_questions(data):
        """Claude asks you something with choices: show them, send your answers back."""
        async with asking:
            return await _answer_questions(data)

    async def _answer_questions(data):
        questions = data.get("questions") or []
        answers = {}
        for q in questions:
            options = [o for o in (q.get("options") or []) if isinstance(o, dict)]
            print("\n" + c("33", "Claude asks: ") + visible(str(q.get("question", ""))))
            for number, option in enumerate(options, 1):
                text = visible(str(option.get("label", "")))
                if option.get("description"):
                    text += f": {visible(str(option['description']))}"
                print(f"  {number}. {text}")
            several = bool(q.get("multiSelect"))
            await console.forget_typed_ahead()
            reply = await console.ask(("Your answer (numbers separated by commas" if several else
                                       "Your answer (a number") + ", or type your own): ")
            if not isinstance(reply, str):
                return PermissionResultDeny(message="The user stopped this.", interrupt=True)
            reply = reply.strip()
            if not reply:
                return PermissionResultDeny(message="The user did not answer.")
            if KEY_PATTERN.search(reply):
                print(c("31", KEY_IN_CHAT))
                return PermissionResultDeny(message="The user did not answer.")
            picks = [p.strip() for p in reply.split(",")] if several else [reply]
            if all(p.isdigit() and 1 <= int(p) <= len(options) for p in picks):
                labels = [str(options[int(p) - 1].get("label", "")) for p in picks]
                answers[str(q.get("question", ""))] = labels if several else labels[0]
            else:
                answers[str(q.get("question", ""))] = reply   # the user's own words
        return PermissionResultAllow(updated_input={"questions": questions, "answers": answers})

    async def ask_permission(tool, data, _context):
        if tool == "AskUserQuestion":
            return await answer_questions(data)
        async with asking:
            return await _ask_permission(tool, data)

    async def _ask_permission(tool, data):
        path = data.get("file_path") or data.get("notebook_path")
        outside = outside_read(tool, data, cwd)
        if tool in READ_TOOLS and not outside:
            return PermissionResultAllow(updated_input=data)   # reading in this project
        if tool in EDIT_TOOLS and path \
                and inside(cwd, path) and not is_protected(cwd, path):
            return PermissionResultAllow(updated_input=data)   # file edits in this project
        # Reads and edits that get this far are outside the project or change a
        # settings file: they ask every time, "always" is not offered for them.
        file_call = tool in READ_TOOLS or tool in EDIT_TOOLS
        command = data.get("command")
        far = isinstance(command, str) and reaches_outside(command, cwd)
        found = programs(command) if isinstance(command, str) else None
        progs = sorted(set(found or []))
        if isinstance(command, str):
            if progs and all(p in always_programs for p in progs) and not far:
                return PermissionResultAllow(updated_input=data)
        elif tool in always and not file_call:
            return PermissionResultAllow(updated_input=data)

        def where(place: str) -> str:   # the place, and where a link in it really leads
            real = os.path.realpath(cwd / os.path.expanduser(place))
            typed = os.path.abspath(cwd / os.path.expanduser(place))
            return visible(place) + ("" if real == typed else f" -> {visible(real)}")

        if isinstance(command, str) and command.strip():
            shown = visible(command.strip())                     # the whole command
            if far and progs and all(p in always_programs for p in progs):
                shown += ("\n  (it reaches outside this project, so cmon asks even "
                          "after \"always\")")
            lines = command.strip().count("\n") + 1
            if lines > 20:
                shown += f"\n  (this command has {lines} lines: scroll up and read all of it)"
        elif outside:
            shown = f"{where(outside)}  (outside this project folder)"
        elif path and not inside(cwd, path):
            shown = f"{where(path)}  (outside this project folder)" + describe_change(tool, data)
        elif path and is_protected(cwd, path):
            shown = (f"{where(path)}  (a settings file for git, Claude or your editor)"
                     + describe_change(tool, data))
        elif tool == "Skill":
            shown = (f"{describe_fully(tool, data)}\n  (a skill can bring hooks that run commands: "
                     "allow it only if you trust where it comes from)")
        else:
            shown = describe_fully(tool, data)
        print("\n" + c("33", f"Claude wants to use {tool}: ") + shown)
        await console.forget_typed_ahead()   # only an answer typed after the question counts
        what = visible(", ".join(progs)) if progs else "this tool"
        once_only = (isinstance(command, str) and not progs) or file_call
        offer = "" if once_only else f"[a]lways for {what} until you quit / "
        answer = await console.ask(f"Allow? [y]es / [n]o / {offer}or type what to do instead: ")
        if not isinstance(answer, str):
            return PermissionResultDeny(message="The user stopped this.", interrupt=True)
        answer = answer.strip()
        if answer.lower() in ("y", "yes"):
            return PermissionResultAllow(updated_input=data)
        if answer.lower() in ("a", "always"):
            if progs:
                always_programs.update(progs)
                print(c("2", f"OK: {what} will run without asking until you quit, with any "
                             "arguments, unless a command reaches outside this project (your "
                             "home folder, .., another folder, a web address, git config, a "
                             "global install). It can't see what scripts or project files do."))
            elif file_call:
                print(c("2", "Allowed this once. \"Always\" isn't offered for reads and edits "
                             "outside the project or for settings files."))
            elif isinstance(command, str):
                print(c("2", "Allowed this once. \"Always\" isn't offered for a command that runs a "
                             "program by its path, sets a variable first, uses a wrapper or a "
                             "redirection."))
            else:
                always.add(tool)
            return PermissionResultAllow(updated_input=data)
        if answer.lower() in ("", "n", "no"):
            return PermissionResultDeny(message="The user declined this action.")
        if KEY_PATTERN.search(answer):
            print(c("31", KEY_IN_CHAT))
            return PermissionResultDeny(message="The user declined this action.")
        return PermissionResultDeny(message=f"The user declined and said: {answer}")

    handoff = cwd / "HANDOFF.md"
    base_note = ("You are running in cmon, a terminal fallback for Claude Code, and every token is "
                 "billed to the user's API credits. Work efficiently: don't re-read files you have "
                 "already read, avoid unnecessary exploration, and keep replies short. cmon blocks "
                 "every command that deletes files or discards changes: if something should be "
                 "deleted, name it, say why, and give the user the command to run themselves.")

    def make_note(sources: list) -> str:
        # A HANDOFF.md in a project whose setup you didn't load is not presented as yours.
        if handoff.exists() and sources:
            return base_note + (" A HANDOFF.md file in the working directory describes where the "
                                "previous Claude Code session stopped. Read it before doing "
                                "anything else.")
        return base_note

    setup = {"found": None, "sources": ["project"]}

    async def choose_sources(again: bool = False) -> bool:
        """A project can bring its own Claude setup: settings, skills, agents and
        commands. They can run commands, approve tools and change where requests
        go. Fine in your own project, risky in one you just downloaded, so ask.
        On /new (again=True) it asks only if the setup changed. False: stop."""
        found = (project_setup(cwd), setup_fingerprint(cwd))   # what is there, what it says
        if again and found == setup["found"]:
            return True
        setup["found"] = found
        items, refuse = found[0]
        setup["sources"] = ["project"]
        if refuse:
            setup["sources"] = []
            print(c("31", "cmon won't load this project's Claude setup (settings, skills, CLAUDE.md):"))
            for reason in refuse:
                print("  - " + visible(reason))
        elif items:
            print(c("33", ("This project's Claude setup has changed. " if again else
                           "This project brings its own Claude setup. ")
                    + "It can run commands by itself, approve tools and change how cmon works. "
                      "Only load it if you trust this project:"))
            for item in items:
                print("  - " + visible(item))
            await console.forget_typed_ahead()   # only an answer typed after the question counts
            answer = await console.ask("Load it? [y/N] ")
            if answer is INTERRUPTED:
                print("Stopped." if again else "Stopped. Nothing was sent.")
                return False
            if not (isinstance(answer, str) and answer.strip().lower() in ("y", "yes")):
                setup["sources"] = []
                print("OK: no project settings, skills or CLAUDE.md this time.")
        return True

    last_handoff = {"line": None}

    def show_handoff() -> None:
        """Say whether Claude is told to read HANDOFF.md, when that changes."""
        line = None
        if handoff.exists():
            line = ("Found HANDOFF.md: Claude will read it first." if setup["sources"] else
                    "Found HANDOFF.md, but Claude won't be told to read it: this project's setup "
                    "is not loaded.")
        if line and line != last_handoff["line"]:
            print(line)
        last_handoff["line"] = line

    def spent() -> float:
        # A picked-up conversation starts from the spend saved in it ("restored").
        return state["spent_before"] + state["session_total"] - state["restored"]

    def over_budget() -> bool:
        if args.budget is not None and spent() >= args.budget:
            print(c("31", f"Budget reached ({money(spent())} of ${args.budget:.2f}). Restart with a "
                          "higher --budget to go on."))
            return True
        return False

    def show(msg) -> None:
        if isinstance(msg, SystemMessage) and msg.subtype == "init":
            source = msg.data.get("apiKeySource")
            if source and source != "ANTHROPIC_API_KEY":
                print(c("31", f"Warning: billing source is '{source}', not your API key. "
                              "Type /quit and check your setup."))
            state["model"] = msg.data.get("model", state["model"])
        elif isinstance(msg, AssistantMessage):
            if msg.error:
                print(c("31", "Error: " + ERROR_HELP.get(msg.error, msg.error)))
            for block in msg.content:
                if isinstance(block, TextBlock) and block.text.strip():
                    print("\n" + block.text.strip())
                elif isinstance(block, ToolUseBlock):
                    print(c("2", f"  > {block.name}: {describe(block.name, block.input)}"))
        elif isinstance(msg, ResultMessage):
            turn = 0.0
            if msg.total_cost_usd is not None:
                if msg.total_cost_usd < state["session_total"]:   # nothing was carried over after all
                    state["session_total"] = state["restored"] = 0.0
                turn = msg.total_cost_usd - state["session_total"]
                state["session_total"] = msg.total_cost_usd
            print(c("2", f"\n[${turn:.3f} this reply | {money(spent())} so far | {state['model']}]"))
            if state["stopping"]:
                print("Reply stopped. The conversation is still here: carry on.")
            elif msg.is_error:
                detail = msg.result or ", ".join(msg.errors or []) or msg.subtype
                print(c("31", f"Stopped: {detail}"))
                if "budget" in (msg.subtype or ""):
                    print("Budget reached. Restart with a higher --budget if you want to go on.")

    async def run_reply(client, text: str) -> None:
        await client.query(text)
        async for msg in client.receive_response():
            show(msg)

    try:
        # In your home folder, or above it, all your files would count as the project:
        # Claude could read and edit them without asking.
        home = Path.home().resolve()
        if cwd == home or cwd in home.parents:
            print(c("33", f"You started cmon in {cwd}. cmon treats the folder it starts in as the "
                          "project, so Claude could read and edit everything in it without asking, "
                          "including your SSH keys, shell settings and other projects. Start cmon "
                          "in a project folder instead."))
            await console.forget_typed_ahead()
            answer = await console.ask("Start here anyway? [y/N] ")
            if not (isinstance(answer, str) and answer.strip().lower() in ("y", "yes")):
                print("Stopped. Nothing was sent.")
                return

        # Which conversation to pick up, if any. Ask first: it can be large.
        resume = None
        if args.cont:
            found = find_session_to_continue(cwd)
            if not found:
                print("No earlier conversation found in this folder. Starting a fresh one.")
            else:
                info, kind, tokens, saved = found
                print("Found this conversation:\n" + describe_session(info, kind, tokens, args.model))
                await console.forget_typed_ahead()
                answer = await console.ask("Pick it up? [y/N] ")
                if answer is INTERRUPTED:
                    print("Stopped. Nothing was sent.")
                    return
                if isinstance(answer, str) and answer.strip().lower() in ("y", "yes"):
                    resume = info.session_id
                    # The agent counts the spend saved in the conversation as already spent.
                    state["session_total"] = state["restored"] = saved or 0.0
                    # A picked-up conversation keeps its old system prompt, so cmon's
                    # note goes into the first message instead.
                    state["note_first"] = True
                else:
                    print("Starting a fresh conversation instead.")

        if not await choose_sources():
            return

        budget = "none (use --budget to set one)" if args.budget is None \
            else f"${args.budget:.2f}"
        print(c("1", "cmon") + f"  |  model: {args.model}  |  budget: {budget}  |  {cwd}")
        show_handoff()
        if not ctrl_c_safe:
            print(c("33", "Note: in this setup Ctrl+C ends the conversation instead of the reply."))
        print("Type /help for commands. " + ("Ctrl+C stops a reply." if ctrl_c_safe else
                                             "Use /quit to exit."))
        if FIRST_RUN:   # the first time, show the commands once
            print("\n" + HELP_TEXT)

        while True:  # one pass per conversation; /new starts another
            note = make_note(setup["sources"])
            options = ClaudeAgentOptions(
                model=state["model"],
                system_prompt={"type": "preset", "preset": "claude_code", "append": note},
                setting_sources=setup["sources"],  # this project's CLAUDE.md and settings, not your personal add-ons
                strict_mcp_config=True,           # no MCP servers (connections to other apps)
                # On macOS and Linux the agent leaves out its search tools and searches
                # with shell commands, which would all ask. Naming the tools brings them
                # back; the guard still asks before searching outside the project.
                allowed_tools=["Glob", "Grep"],
                permission_mode="default",        # everything else goes to ask_permission
                can_use_tool=ask_permission,
                hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[guard], on_failure="block")]},
                max_budget_usd=None if args.budget is None else max(args.budget - spent(), 0.01),
                resume=resume,
                # Work on a copy: the Claude Code conversation may still be open
                # (in VS Code, say), and two programs writing one file lose messages.
                fork_session=resume is not None,
                settings=FLAG_SETTINGS,
                cwd=str(cwd),
                env={"ANTHROPIC_API_KEY": api_key,
                     # The agent keeps the key for its own requests, but the commands
                     # it runs (and hooks) get an environment without it.
                     "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
                     # Otherwise the agent gets an "advisor" tool that runs on Opus
                     # and reads the whole conversation at Opus prices.
                     "CLAUDE_CODE_DISABLE_ADVISOR_TOOL": "1",
                     # Claude Code's personal "auto memory" would load here too, and
                     # writing to it skips cmon's question.
                     "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                     # "@path" in a message would attach that file before cmon's
                     # guard sees a read. Claude reads files through its tools instead.
                     "CLAUDE_CODE_DISABLE_FILE_MENTIONS": "1"},
            )
            resume = None
            start_new = False
            async with ClaudeSDKClient(options=options) as client:
                state["client"] = client
                # Who pays? Check before anything is sent.
                info = await client.get_server_info() or {}
                source = (info.get("account") or {}).get("apiKeySource")
                if source != "ANTHROPIC_API_KEY":
                    print(c("31", f"Stopped before sending anything: the billing source is "
                                  f"'{source or 'unknown'}', not your API key, so this could use "
                                  f"your plan. Check your setup: {SETUP_URL}"))
                    return
                if spent() == 0:
                    print("Billing: your API key (checked).")
                while True:
                    text = await console.read_message()
                    if text is None or text is INTERRUPTED:
                        text = "/quit"
                    text = text.strip()
                    if not text:
                        continue
                    if KEY_PATTERN.search(text):
                        print(c("31", KEY_IN_CHAT))
                        continue
                    command = text if "\n" not in text else ""   # commands are one line
                    if command in ("/quit", "/exit", "/q"):
                        print(f"Spent about {money(spent())} this run. "
                              "The Console has the exact figures.")
                        return
                    if command == "/help":
                        print(HELP_TEXT)
                        continue
                    if command == "/cost":
                        print(f"About {money(spent())} this run (an estimate; the Console is exact).")
                        continue
                    if command == "/model" or command.startswith("/model "):
                        parts = command.split()
                        if len(parts) == 2:
                            try:
                                await client.set_model(parts[1])
                            except Exception as e:   # a typo must not end the run
                                print(c("31", f"Could not switch to {visible(parts[1])}: {e}"))
                                continue
                            state["model"] = parts[1]
                            print(f"Model set to {visible(parts[1])}.")
                        elif len(parts) == 1:
                            print(f"Current model: {state['model']}")
                        else:
                            print("Usage: /model NAME (one name, for example /model haiku)")
                        continue
                    if command == "/new":
                        if over_budget():
                            continue
                        start_new = True
                        break
                    if over_budget():
                        continue
                    if state["note_first"]:
                        state["note_first"] = False
                        text = f"(A note from cmon, the program this conversation now runs in: {note})\n\n{text}"
                    state["stopping"] = False
                    state["reply"] = asyncio.ensure_future(run_reply(client, text))
                    try:
                        await state["reply"]
                    except asyncio.CancelledError:
                        if state.get("quit"):
                            print(f"Spent about {money(spent())} this run.")
                            return
                        raise
                    finally:
                        state["reply"] = None
                        state["stopping"] = False
            state["client"] = None
            if start_new:
                state["spent_before"] = spent()
                state["session_total"] = state["restored"] = 0.0
                state["note_first"] = False
                # The project may have changed meanwhile (another branch, say).
                if not await choose_sources(again=True):
                    print(f"Spent about {money(spent())} this run.")
                    return
                show_handoff()
                print("Started a fresh conversation.")
    finally:
        signal.signal(signal.SIGINT, previous_handler)


def main() -> None:
    # The cmon command starts uv outside your project (see ensure_sdk and the
    # README) and passes the folder you started in as CMON_DIR.
    folder = os.environ.pop("CMON_DIR", "")
    if folder and os.name == "nt" and os.path.normcase(os.path.abspath(folder)) == \
            os.path.normcase(os.environ.get("SystemRoot", "C:\\Windows")):
        # cmd can't work in a network folder (\\server\share) and falls back to Windows'
        sys.exit("cmon can't start in a network folder from cmon.cmd. Map the folder to a drive "
                 "letter, or copy the project to your computer, and start cmon there.")
    if folder:
        try:
            os.chdir(folder)
        except OSError as e:
            sys.exit(f"cmon can't open the folder it was started in ({e}).")
    parser = argparse.ArgumentParser(
        prog="cmon",
        description="come-on-do-something: keep coding on your plan's monthly API credits "
                    "when Claude Code hits a limit.",
        epilog=f"Setup guide: {SETUP_URL}")
    parser.add_argument("--model", default="sonnet",
                        help="sonnet, opus, haiku or a full model id (default: sonnet)")
    parser.add_argument("--budget", type=float, default=None,
                        help="optional: stop after about this many USD of usage this run "
                             "(the last reply can go a little over)")
    parser.add_argument("--continue", dest="cont", action="store_true",
                        help="pick up a copy of your most recent Claude Code conversation in this "
                             "folder (shows its size and cost, and asks first)")
    parser.add_argument("--new-key", action="store_true",
                        help="enter a new API key and replace the saved one")
    parser.add_argument("--version", action="version", version=f"cmon {VERSION}")
    args = parser.parse_args()
    if args.budget is not None and args.budget <= 0:
        parser.error("--budget must be more than 0")

    ensure_sdk()
    if os.name == "nt":
        os.system("")   # lets the Windows console show colours
    api_key = get_api_key(args.new_key)
    if os.environ.get("ANTHROPIC_API_KEY"):
        print(c("33", "Note: ANTHROPIC_API_KEY is set in your shell. Your normal Claude Code may "
                      f"then bill the API instead of your plan. See {SETUP_URL}"))

    run(args, api_key)


def run(args: argparse.Namespace, api_key: str) -> None:
    import asyncio
    status = 0
    try:
        asyncio.run(chat(args, api_key))
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nStopped.")
    except Exception as e:  # show a short message instead of a long traceback
        print(f"\n{type(e).__name__}: {e}\nIf this mentions credit or authentication, check your "
              f"key and credit at https://platform.claude.com, or see {SETUP_URL}", file=sys.stderr)
        status = 1
    # The agent has been shut down by now. Exit at once: the thread that reads
    # the keyboard is still waiting for a line, and a normal exit would wait
    # for it (until you press Enter).
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)


if __name__ == "__main__":
    main()
