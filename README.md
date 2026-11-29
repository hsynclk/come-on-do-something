# come-on-do-something

Keep coding when Claude Code hits its 5-hour or weekly limit, on the monthly API credits
included with Max, Ultra and Team plans.

You type `cmon` in the same folder and carry on. cmon is a small terminal coding agent built on
the Claude Agent SDK. It bills a Claude Console API key, not your plan, so your plan limits
stay untouched. It is free and open source (MIT).

> Not made by or affiliated with Anthropic. "Claude" and "Claude Code" are trademarks of
> Anthropic.

## Who it is for

- **Max** ($100 of API credit a month), **Ultra** ($200), or **Team** ($20 per Standard seat,
  $100 per Premium seat, $500 a month at most).
- Not Free, Pro or Enterprise: those plans get no monthly API credits.
- A key from any other Console organization works too, but then that organization pays, not
  your monthly credit.

Figures from Anthropic's help article
[Monthly API credits for Max, Ultra, and Team plans](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans),
read on Sat Nov 28 2026. Check it yourself: Anthropic can change these rules.

## Quick start

1. Claim your credits and create an API key: [SETUP.md](SETUP.md) walks you through it
   (about 5 minutes).
2. Install [uv](https://docs.astral.sh/uv/). It also brings the right Python.
3. Download `cmon.py` to a folder **outside your projects** (see below). Inside a project,
   Claude could edit cmon itself without asking, because edits inside a project run unasked.
4. Make it a `cmon` command (see below).
5. In your project folder, type `cmon`. The first time cmon runs (also `cmon --version`), it
   downloads about 170 MB (the Agent SDK) once. On its first start, cmon asks for your key
   (hidden as you paste), can save it, and shows its commands. If your shell already has a key
   in `ANTHROPIC_API_KEY`, cmon still asks and shows that key's last 4 characters: Enter uses
   it, but it may come from another Console organization than the one with your monthly credit.

**Tip: set it up and try it before you need it,** while you still have Claude Code usage left.
Keep Claude Code open next to it: it can walk you through [SETUP.md](SETUP.md) and this README
with you, and explain what cmon shows. Then you know cmon when your limit hits.

**macOS or Linux:**

```sh
mkdir -p ~/tools && curl -fsSL -o ~/tools/cmon.py https://raw.githubusercontent.com/hsynclk/come-on-do-something/main/cmon.py
```

**Windows (PowerShell):**

```powershell
New-Item -ItemType Directory -Force "$HOME\tools" | Out-Null; Invoke-WebRequest https://raw.githubusercontent.com/hsynclk/come-on-do-something/main/cmon.py -OutFile "$HOME\tools\cmon.py" -UseBasicParsing
```

You can also start cmon with `python3 ~/tools/cmon.py` (Windows: `py $HOME\tools\cmon.py`).
With uv installed, it hands over to uv the same way the `cmon` command does. Without uv, it
needs Python 3.10 or newer and sets itself up once in `~/.cmon/` (on Debian or Ubuntu, install
`python3-venv` first: `sudo apt install python3-venv`). Python 3.7 to 3.9 get a message on how
to install uv. Python 3.6 and older stop with a SyntaxError: install uv and use the `cmon`
command.

## Make it a `cmon` command

The `cmon` command starts uv outside your project and tells cmon which folder you are in. The
end of this section says why.

**macOS (zsh):** open a new terminal after installing uv, run this, then open another new
terminal and type `cmon --version`:

```sh
uv_path="$(command -v uv)"; case "$uv_path" in /*) cat >> ~/.zshrc <<EOF
cmon() { CMON_DIR="\$PWD" "$uv_path" run --no-config --directory ~/tools cmon.py "\$@"; }
EOF
;; *) echo "uv not found by its full path: open a new terminal, then run this again." ;; esac
```

It writes a line like `cmon() { CMON_DIR="$PWD" "/opt/homebrew/bin/uv" run ... }` into
`~/.zshrc`: uv by its full path, so a program called `uv` in a project folder can't run instead.
If you move or reinstall uv somewhere else, delete that line and run this again.

**Without uv:** the same idea with Python (3.10 or newer):

```sh
py_path="$(command -v python3)"; case "$py_path" in /*) cat >> ~/.zshrc <<EOF
cmon() { "$py_path" ~/tools/cmon.py "\$@"; }
EOF
;; *) echo "python3 not found by its full path." ;; esac
```

**Linux (bash):** either of these, with `~/.bashrc` in place of `~/.zshrc`.

If your `~/.zshrc` (or `~/.bashrc`) already has a line that starts with `alias cmon=`, delete
that line first. Otherwise the shell shows an error and keeps the old `cmon`. Then download
`cmon.py` again with the command above: an older `cmon.py` doesn't know `CMON_DIR` and would
work in `~/tools` instead of your project.

**Windows (PowerShell):** after installing uv, open a new terminal (in VS Code, restart VS
Code), then run this. It puts `cmon.cmd` next to uv, whose folder is already on your PATH. The
file names uv by its full path, so a program called `uv` inside a project can't run instead:

```powershell
Set-Content -Path (Join-Path (Split-Path (Get-Command uv).Source) "cmon.cmd") -Encoding Ascii -Value @('@setlocal', '@set "CMON_DIR=%CD%"', '@"%~dp0uv.exe" run --no-config --directory "%USERPROFILE%\tools" cmon.py %*')
```

It writes these three lines:

```bat
@setlocal
@set "CMON_DIR=%CD%"
@"%~dp0uv.exe" run --no-config --directory "%USERPROFILE%\tools" cmon.py %*
```

After you have used Ctrl+C, Windows may ask "Terminate batch job (Y/N)?" when cmon ends:
either answer is fine. `cmon.cmd` can't start in a network folder (`\\server\share`): map it
to a drive letter first.

Windows is not tested on a real machine yet. Please open an issue if something breaks there.

**Why not `uv run ~/tools/cmon.py`?** Started in your project folder, uv reads the project's
own uv settings (`uv.toml`, or `[tool.uv]` in `pyproject.toml`). So a project you downloaded
could choose where the Agent SDK is downloaded from, or force a fresh download. And with an
empty uv cache, uv's search for a Python runs the one in the project's `.venv` folder, a
program that came with the project. `--no-config` stops the first, and starting uv in
`~/tools` stops the second (checked with uv 0.11.7). `--no-config` also skips your own
`~/.config/uv/uv.toml`, but uv's environment variables still apply, for example
`UV_DEFAULT_INDEX` for a mirror. If you activated a project's virtual environment yourself
(`VIRTUAL_ENV`), uv still uses it.

## Using it

```text
cmon                      start a conversation (model: sonnet)
cmon --model opus         choose a model: sonnet, opus, haiku or a full model id
cmon --continue           pick up a copy of your most recent Claude Code conversation here
cmon --budget 5           optional: stop after about $5 this run
cmon --new-key            enter a new API key
cmon --help               list all options
cmon --version            show the version
```

While chatting:

| Type | What happens |
| --- | --- |
| `/model NAME` | switch model (`/model` alone shows the current one) |
| `/cost` | rough spend so far this run |
| `/new` | start a fresh conversation |
| `/help` | list these commands |
| `/quit` | exit (Ctrl+D also quits) |
| Paste several lines | press Enter once more, and they go as one message (Ctrl+C drops them) |
| `"""` | on its own line, starts and ends a multi-line message you type or paste |
| Ctrl+C | during a reply: stops it (press again to quit). At Claude's question: answers no and stops the reply. At the prompt, or at a question before the chat starts: quits |

A two-line paste is the exception when its last line has no line break: the first line goes
alone, because the terminal holds back the unfinished line. For an exact block, type `"""` on
its own line, paste, then type `"""` on its own line again. If cmon can't keep Ctrl+C away from
the agent, its start screen says so: then Ctrl+C during a reply ends the conversation.

If a file named `HANDOFF.md` is in the folder, cmon tells Claude to read it first. Ask Claude
Code to write one before it runs out, and cmon picks up from there. If the project brings its
own Claude setup and you don't load it, or cmon refuses it (see [Safety](#safety)), cmon says
so and doesn't tell Claude to read `HANDOFF.md`. In a project with no setup of its own, such as
one you downloaded, Claude is still told to read it: if you didn't write it, read it yourself
first.

## Safety

cmon runs commands on your computer. Read what it asks before you say yes.

- **It blocks deleting commands.** A built-in guard blocks the common commands that delete
  files or throw away changes (`rm`, `git clean`, `git reset --hard` and similar). Claude tells
  you which file and why, and gives you the command to run yourself. The guard can miss others,
  so every other command asks first, unless you answered "always" for its program (below).
- **It asks before each shell command**, and shows the whole command. Hidden control
  characters are shown as codes, so a command can't redraw itself on screen. Line breaks are
  kept, so a long command can scroll off the top: scroll up and read all of it. For a command
  over 20 lines, the question says so.
- **"Always"** lasts until you quit. For a command, it allows that program (for example `git`)
  with any arguments. It isn't offered for a command that runs a program by its path (`./git`),
  sets a variable first, uses a wrapper (`sudo`, `env`) or a shell (`bash`, `cmd.exe`,
  `powershell.exe`, `wsl`), has a redirection (`>`), runs other programs (`find -exec`,
  `fd -x`), talks to other computers (`curl`, `wget`, `ssh`, `scp`, `rsync` and the like), or
  has quoted text that looks like more commands. It never covers the deletes the guard blocks.
  Even after "always", a command asks every time when it reaches outside the project: your home
  folder (`~`, `~name`, `$HOME`, `$USERPROFILE`, `$env:USERPROFILE`, `%USERPROFILE%` or its full
  path), a parent folder (`..`), another absolute path (also one joined to an option, as in
  `-o/tmp/x`), a link in the project that leads out, a web or network address (`https://...`,
  `git@host:`), or settings outside the project (`git config`, `git -c`, global installs such as
  `npm -g`). cmon spots these by how the command is written, so it can miss a place reached
  another way, for example through a variable, a script, or a `cd` into a link first. For other
  tools, such as the web or a skill, "always" allows that tool. For reads and edits outside the
  project, and edits to settings files, "always" isn't offered: "a" there allows only that one
  call.
- **A command can run files Claude has changed.** The question and the guard read only the
  command's text. They can't see where a script, a variable or a program's own settings lead.
  `npm test`, `make`, `pytest` or `python3 script.py` run whatever the project's files say, and
  `git` runs its hooks and the commands in its settings. Claude edits project files without
  asking (only `.git`, `.claude`, `.vscode`, `.idea` and `.mcp.json` ask first). If Claude
  changed such a file, check the change (`git status`, `git diff`) before you say yes. Don't
  answer "always" for programs that run project files if you haven't checked Claude's changes.
- **File edits inside your project run without asking.** They can overwrite or empty a file, so
  use git. Edits outside the project folder, and to settings such as `.git`, `.claude`,
  `.vscode`, `.idea` and `.mcp.json` (at any depth), ask every time. The question shows the
  whole change, with line counts: the old and new text, or the new content.
- **Reading and searching inside your project run without asking.** Anywhere else asks every
  time, and the question shows where a link really leads.
- **Your key:** cmon blocks Claude's file and search tools from the key folder `~/.cmon`, and
  any command that names `.cmon`. The commands Claude runs don't get the key in their
  environment. A command could still read the key file another way, for example through a
  wildcard or a script, so read each command before you say yes.
- **Variables in your shell:** before the agent starts, cmon removes `ANTHROPIC_BASE_URL` and
  `ANTHROPIC_UNIX_SOCKET`, with a note if they pointed anywhere but `api.anthropic.com`. People
  set `ANTHROPIC_BASE_URL` to use Claude Code with another provider (DeepSeek, GLM) or a
  gateway: with cmon, your key and messages don't go there. cmon also removes
  `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN`, so the agent can't fall back to your
  claude.ai login. If your shell switches Claude Code to another provider
  (`CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` and the like), cmon stops before sending
  anything. Other Claude Code variables exported in your shell, such as
  `CLAUDE_CODE_EFFORT_LEVEL` or `MAX_THINKING_TOKENS`, still apply.
- **A downloaded project:** before loading a project's own Claude setup (settings, hooks,
  skills, agents, commands, workflows, output styles, routines), cmon names what it found and
  asks. Only an answer typed after the question counts. It looks in the folder you start in,
  its parents up to the top of the git repository (without git: up to your home folder, which
  is left out; outside your home folder, up to the top of the disk), and the folders below. It
  refuses settings that change where requests go, and instruction files that link to your key
  or out of the project. Skills can't run shell commands while they load. If you load a
  project's hooks and a hook runs a script in the project, Claude can change that script without
  asking, and the hook then runs the new version. `/new` checks again
  and asks again if the setup's files changed (another branch, say). And the `cmon` command starts
  uv outside the project, so uv doesn't use the project's uv settings or its `.venv` folder for
  cmon itself, unless you activated that `.venv` yourself.
- **Only the project's own setup loads:** its `CLAUDE.md` files, `.claude/settings.json`,
  rules, skills and commands. Your personal setup does not: `~/.claude/CLAUDE.md`,
  `CLAUDE.local.md`, `.claude/settings.local.json`, plugins, MCP servers and auto memory. Organization (managed)
  settings still apply.
- **Starting cmon in your home folder asks first**, because all your files would then count as
  the project.
- **`@file` in a message does not attach the file.** Ask Claude to read it instead, so the read
  goes through cmon's checks.

## What it costs

- Every message costs a little of your credit. cmon shows a rough cost after each reply. The
  Console has the exact figures.
- With `--budget`, cmon stops sending once the budget is used up, also after `/new`.
- In our tests on Haiku (Nov 2026), a tiny message cost about $0.001 to $0.004. Picking up a
  259,000-token Claude Code conversation with `--continue` cost $0.137 for the first message.
  Bigger models and bigger tasks cost more. Sonnet is the default.
- **The monthly credit is your limit** if the linked organization has no other credits, you add
  no card, and you leave auto-reload off. Then requests stop until next month. See
  [SETUP.md](SETUP.md).
- `--continue` re-sends the whole earlier conversation, so cmon shows its size and a rough cost,
  and asks first. It works on a copy, so the original Claude Code conversation is left as it was.

## Is this allowed?

It is a grey area, so here are the facts from Anthropic's pages (read Sat Nov 28 2026). Read
them yourself and decide.

- **For:** the help article says the credits cover "claude -p and the Claude Agent SDK when you
  run them yourself with an API key from your linked Claude Console organization".
- **Against:** the same article's FAQ says "The credits are for building your own apps and
  agents on the Claude Platform. They don't cover interactive Claude Code sessions or extra
  usage after you hit your plan's limits." Its list of what the credits don't apply to includes
  "Extra usage in Claude, Claude Code, or Claude Cowork", a paid plan feature. The article does
  not say which one the FAQ means.
- **Also:** the
  [Claude Code plan article](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan)
  says "Monthly API credits included with the Max plan can't be used in Claude Code or the
  Claude apps, including for usage credits."
- **What cmon is:** your own agent on the Agent SDK. The SDK runs Claude Code's engine, and cmon
  uses Claude Code's system prompt. What differs is the billing: Agent SDK usage on your own API
  key. In our tests, the agent reported the API key as the billing source, and the Console showed
  the usage on the key.
- Anthropic can change its rules. Check the articles before you rely on this.

## More

- [DESIGN.md](DESIGN.md): every design choice, and why.
- [BUILD_PROMPT.md](BUILD_PROMPT.md): a prompt to build your own version with Claude Code,
  step by step, using this repository as the example.
- [tests/](tests/README.md): offline tests for macOS and Linux, free to run.
- [LICENSE](LICENSE): MIT.
