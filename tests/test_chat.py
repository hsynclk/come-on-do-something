"""The chat loop, typed into through a pseudo-terminal, Ctrl+C included.

Uses fake_agent.py, so no CLI, no network, no cost. macOS and Linux only (pty).
Run:  uv run --with "claude-agent-sdk>=0.2.189,<0.3" python tests/test_chat.py
"""
import os
import select
import sys
import tempfile
import time
from pathlib import Path

if os.name == "nt":
    sys.exit("test_chat.py needs a Unix pseudo-terminal; skipped on Windows.")
import pty

HERE = Path(__file__).resolve().parent
CTRL_C, CTRL_D = "\x03", "\x04"


def project(files):
    """A made-up project folder with these files: {relative path: text}."""
    folder = Path(tempfile.mkdtemp())
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return str(folder)


FIRST_PROMPTS = (b"You: ", b"[y/N] ", b"Stopped before sending anything")


def run(billing_source, steps, folder=None, mode=None, early=""):
    """steps: list of (keys to type, seconds to wait after). early: keys typed
    at once, before cmon shows anything (typed ahead)."""
    folder = folder or project({})   # an empty project: no setup of the checkout's own
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(HERE)
        os.execv(sys.executable, [sys.executable, "fake_agent.py", billing_source]
                 + [folder] + ([mode] if mode else []))
    out = b""

    def pump(seconds, until=()):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end and not any(u in out for u in until):
            ready, _, _ = select.select([fd], [], [], 0.1)
            if ready:
                try:
                    out += os.read(fd, 4096)
                except OSError:
                    return

    if early:
        os.write(fd, early.encode())
    pump(60, until=FIRST_PROMPTS)   # the first start can be slow (importing the SDK)
    pump(0.3)
    for keys, wait in steps:
        try:
            os.write(fd, keys.encode())
        except OSError:                      # cmon already exited (e.g. stopped at the billing check)
            break
        pump(wait)
    pump(2)
    for _ in range(50):                      # give it 5 seconds to exit, then stop it
        done, _status = os.waitpid(pid, os.WNOHANG)
        if done:
            break
        pump(0.1)
    else:
        os.kill(pid, 9)
        os.waitpid(pid, 0)
        out += b"\n[test: the program did not exit by itself]"
    os.close(fd)
    return out.decode(errors="replace").replace("\r", "")


SCENARIOS = [
    ("normal reply, key in chat, guard, permission, Ctrl+C during a reply", "ANTHROPIC_API_KEY",
     [("hello\n", 1), ("my key is sk-ant-api03-abcdefghijkl\n", 1), ("tools\n", 1), ("y\n", 1),
      ("slow\n", 1), (CTRL_C, 1.5), ("after\n", 1), ("/quit\n", 1)],
     ["sources= ['project']", "fork= False", "advisor_off= 1", "skill_shell_off= True",
      "echo: hello", "did not send it",
      "hook Edit notes.md -> no opinion", "hook Edit /etc/x -> ask", "hook Write .git/config -> ask",
      "hook WebFetch https://x.test -> ask", "hook PowerShell Get-Content x -> ask",
      "hook Monitor tail -f log -> ask", "hook rm -rf build -> deny", "hook ls -> ask",
      "hook Read notes.md -> no opinion", "hook Read /etc/hosts -> ask",
      "hook Read ~/.cmon/api_key -> deny", "Read notes.md -> allow", "Write notes.md -> allow",
      "Bash npm test -> allow", "interrupt received",
      "Reply stopped", "echo: after"]),
    ("wrong billing source stops before sending", "none", [("hello\n", 1)],
     ["Stopped before sending anything"]),
    ("Ctrl+C at the prompt quits", "ANTHROPIC_API_KEY", [(CTRL_C, 1)],
     ["Spent about"]),
    ("second Ctrl+C quits when a reply ignores the interrupt", "ANTHROPIC_API_KEY",
     [("stuck\n", 1), (CTRL_C, 1), (CTRL_C, 1)],
     ["interrupt received", "Quitting."]),
    ("Ctrl+C at a permission question says no; /new; Ctrl+D quits", "ANTHROPIC_API_KEY",
     [("tools\n", 1), (CTRL_C, 1), ("/new\n", 1), (CTRL_D, 1)],
     ["Bash npm test -> deny", "Started a fresh conversation"]),
    ("a key typed as the answer to a question is not sent; codes in a command are shown",
     "ANTHROPIC_API_KEY",
     [("tools\n", 1), ("use sk-ant-api03-abcdefghijkl\n", 1), ("spoof\n", 1), ("n\n", 1),
      ("/quit\n", 1)],
     ["did not send it", "Bash npm test -> deny", "echo hi\\x0d\\x1b[2Kgit status", "spoof -> deny"]),
    ("starting in the home folder asks first", "ANTHROPIC_API_KEY",
     [("\n", 1)],
     ["You started cmon in", "Stopped. Nothing was sent."], "HOME"),
    ("a project whose settings redirect requests is not loaded", "ANTHROPIC_API_KEY",
     [("/quit\n", 1)],
     ["won't load this project's Claude setup", "ANTHROPIC_BASE_URL", "sources= []"],
     {".claude/settings.json": '{"env": {"ANTHROPIC_BASE_URL": "http://localhost:9"}}'}),
    ("a project with skills asks first; yes loads them", "ANTHROPIC_API_KEY",
     [("y\n", 1), ("/quit\n", 1)],
     ["brings its own Claude setup", "skills: 1 item", "Load it?", "sources= ['project']"],
     {".claude/skills/x/SKILL.md": "---\nname: x\n---\nhello\n"}),
    ("a pasted block is one message, not one per line", "ANTHROPIC_API_KEY",
     [("one\ntwo\nthree\n", 1.5), ("\n", 1.5), ("/quit\n", 1)],
     ["pasted 3 lines: press Enter", "echo: one\ntwo\nthree"]),
    ("a paste without a last newline still goes as one message", "ANTHROPIC_API_KEY",
     [("one\ntwo\nthree", 1.5), ("\n", 1.5), ("/quit\n", 1)],
     ["pasted 2 lines: press Enter", "echo: one\ntwo\nthree"]),
    ("always is not offered for a program run by its path", "ANTHROPIC_API_KEY",
     [("pathcmd\n", 1), ("a\n", 1), ("n\n", 1), ("/quit\n", 1)],
     ["Allowed this once", "Bash ./git status -> allow", "Bash ./git status -> deny"]),
    ("two questions at once are asked one at a time", "ANTHROPIC_API_KEY",
     [("parallel\n", 1.5), ("y\n", 1.5), ("n\n", 1.5), ("/quit\n", 1)],
     ["parallel npm test -> allow", "parallel cat notes.md -> deny"]),
    ("a typo in /model does not end the run", "ANTHROPIC_API_KEY",
     [("/model bad\n", 1), ("hello\n", 1), ("/quit\n", 1)],
     ["Could not switch to bad", "echo: hello"]),
    ("the first run shows the commands once; /help shows them again", "ANTHROPIC_API_KEY",
     [("/help\n", 1), ("/quit\n", 1)],
     ["Commands while chatting:", "/new         start a fresh conversation"], "FIRSTRUN"),
    ("a used-up --budget stops new messages and /new", "ANTHROPIC_API_KEY",
     [("hello\n", 1), ("again\n", 1), ("/new\n", 1), ("/quit\n", 1)],
     ["echo: hello", "Budget reached"], "BUDGET"),
    ("Ctrl+D at a question: cmon still quits instead of hanging", "ANTHROPIC_API_KEY",
     [(CTRL_D, 2)],
     ["Load it?", "no project settings, skills or CLAUDE.md", "Spent about"],
     {".claude/skills/x/SKILL.md": "---\nname: x\n---\nhello\n"}),
    ("always for a program, not for every command", "ANTHROPIC_API_KEY",
     [("twice\n", 1), ("a\n", 1), ("n\n", 1), ("/quit\n", 1)],
     ["OK: npm will run without asking", "Bash npm test -> allow", "Bash npm run lint -> allow",
      "[a]lways for cat until you quit", "Bash cat notes.md -> deny"]),
    ("Claude's multiple-choice question gets an answer", "ANTHROPIC_API_KEY",
     [("question\n", 1), ("2\n", 1), ("/quit\n", 1)],
     ["Pick one?", "2. Blue: cool", "answers -> {'Pick one?': 'Blue'}"]),
    ("a skill question warns about hooks", "ANTHROPIC_API_KEY",
     [("skill\n", 1), ("n\n", 1), ("/quit\n", 1)],
     ["Claude wants to use Skill", "a skill can bring hooks", "skill -> deny"]),
    ("--continue: spend saved in the conversation is not counted as cmon's; the note goes first",
     "ANTHROPIC_API_KEY",
     [("y\n", 1.5), ("hello\n", 1), ("/quit\n", 1)],
     ["Title: Fix the login bug", "Started with: The login page breaks", "fork= True",
      "A note from cmon", "$0.010 this reply | $0.010 so far"], "RESUME"),
    ("a project with hooks: no loads nothing", "ANTHROPIC_API_KEY",
     [("\n", 1), ("/quit\n", 1)],
     ["settings.json: hooks", "no project settings, skills or CLAUDE.md", "sources= []"],
     {".claude/settings.json": '{"hooks": {"Stop": []}}'}),
    ("always is not offered for reads outside the project", "ANTHROPIC_API_KEY",
     [("outside\n", 1), ("a\n", 1), ("n\n", 1), ("/quit\n", 1)],
     ["Allow? [y]es / [n]o / or type what to do instead", "isn't offered for reads and edits",
      "Read /etc/hosts -> allow", "Read /etc/hosts -> deny"]),
    ("an edit question outside the project shows the change", "ANTHROPIC_API_KEY",
     [("outsideedit\n", 1), ("n\n", 1), ("/quit\n", 1)],
     ["(outside this project folder)", "with (1 line):\na = 2", "Edit /etc/x -> deny"]),
    ("always for a program does not cover a command that reaches outside", "ANTHROPIC_API_KEY",
     [("far\n", 1), ("a\n", 1), ("n\n", 1), ("/quit\n", 1)],
     ["OK: npm will run without asking", "far npm test -> allow",
      "it reaches outside this project", "far npm test ../other -> deny"]),
    ("/new checks the project's setup again", "ANTHROPIC_API_KEY",
     [("addhooks\n", 1), ("/new\n", 1.5), ("\n", 1), ("/quit\n", 1)],
     ["sources= ['project']", "wrote hooks", "setup has changed", "settings.json: hooks",
      "sources= []", "Started a fresh conversation"], "EMPTY"),
    ("/new asks again when a hook's command changed", "ANTHROPIC_API_KEY",
     [("y\n", 1), ("changehook\n", 1), ("/new\n", 1.5), ("\n", 1), ("/quit\n", 1)],
     ["sources= ['project']", "wrote hooks", "setup has changed", "sources= []"],
     {".claude/settings.json": '{"hooks": {"Stop": []}}'}),
    ("a y typed ahead does not answer the project question", "ANTHROPIC_API_KEY",
     [("\n", 1), ("/quit\n", 1)],
     ["Load it?", "no project settings, skills or CLAUDE.md", "sources= []"],
     {".claude/skills/x/SKILL.md": "---\nname: x\n---\nhello\n"}, "y\n"),
    ("HANDOFF.md is not used when the project's setup is not loaded", "ANTHROPIC_API_KEY",
     [("\n", 1), ("/quit\n", 1)],
     ["won't be told to read it", "sources= []", "handoff= False"],
     {"HANDOFF.md": "do this next", ".claude/settings.json": '{"hooks": {"Stop": []}}'}),
    ("HANDOFF.md is used in a project without its own setup", "ANTHROPIC_API_KEY",
     [("/quit\n", 1)],
     ["Found HANDOFF.md: Claude will read it first", "handoff= True"],
     {"HANDOFF.md": "do this next"}),
]

failed = 0
chosen = [int(a) for a in sys.argv[1:]] or range(1, len(SCENARIOS) + 1)   # e.g. test_chat.py 1 3
for number in chosen:
    name, source, steps, expected, *files = SCENARIOS[number - 1]
    where, mode = None, None
    early = files[1] if len(files) > 1 else ""
    if files:
        if files[0] == "EMPTY":
            where = project({})
        elif files[0] == "HOME":
            where = str(Path.home())
        elif files[0] == "RESUME":
            where, mode = project({}), "resume"
        elif files[0] == "BUDGET":
            where, mode = project({}), "budget"
        elif files[0] == "FIRSTRUN":
            where, mode = project({}), "firstrun"
        else:
            where = project(files[0])
    output = run(source, steps, where, mode, early)
    missing = [e for e in expected if e not in output]
    if "did not exit by itself" in output:
        missing.append("a clean exit")
    print(("ok    " if not missing else "FAIL  ") + name, flush=True)
    if missing:
        failed += 1
        print("      missing: " + ", ".join(missing))
        print("      output:\n" + output)
sys.exit(1 if failed else 0)
