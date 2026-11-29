# Design choices, and why

cmon is small, but each line has a reason. This file lists the choices we made while building
it, so you can judge them, copy them, or do better. Sources are linked where a choice rests
on Anthropic's rules or docs, with the date we read them.

## 1. Billing

**A dedicated API key, never a global one.** cmon uses `CMON_API_KEY` if it is set, else
`~/.cmon/api_key` (on macOS and Linux readable only by you; on Windows protected like the rest
of your user folder). If neither is there, it shows the setup steps and asks for a key, even
when your shell has `ANTHROPIC_API_KEY`. That key may come from another Console organization
than the one with your monthly credit, so cmon shows its last 4 characters and uses it only if
you press Enter. It passes the key only to the agent it starts. If you exported
`ANTHROPIC_API_KEY` in your shell, your normal Claude Code may bill the API too (it asks once;
`claude -p` always uses the key).

**It removes what would bill your plan or send your key elsewhere.** The agent gets cmon's
environment, and so your shell's. Before the agent starts, cmon removes:

- `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN`, credentials that would win over your key
  or bill your plan. Your claude.ai login stays, but the API key outranks it, and the check
  below stops cmon if anything else would pay. Anthropic's Agent SDK overview also says
  third-party products may not offer claude.ai login
  ([Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview), read Fri Nov 27 2026).
- `ANTHROPIC_BASE_URL` and `ANTHROPIC_UNIX_SOCKET`, which can send your key and your messages to
  another server. People set `ANTHROPIC_BASE_URL` to use Claude Code with other providers
  (DeepSeek, GLM) or a gateway. The check below sees where the key came from, not where
  requests go, so it would not stop this. cmon prints a note when it removes a socket, or a base
  URL other than `api.anthropic.com`.

**It rejects the wrong kind of key.** A subscription token from `claude setup-token`
(`sk-ant-oat...`) would bill your plan; an Admin key cannot run the agent. cmon says so
instead of trying.

**It checks who pays before anything is sent.** Right after connecting, cmon asks the agent
where its credentials came from. If the answer is not "your API key", it stops before your
first message. This also stops cmon when your shell sets a provider switch such as
`CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_VERTEX`; cmon leaves those alone. An earlier
version checked only after the first message, when that message had already been paid for. The
check cannot see which Console organization the key belongs to.

**No default budget.** The monthly credit is a hard limit if the linked organization has no
other credits, no card and no auto-reload: "API requests stop until your next monthly credits
arrive" (help article, read Sat Nov 28 2026). A second, made-up limit would only get in the way.
`--budget` is there for anyone who wants a lower one. It counts the whole run and can go over by
the one reply that crosses it (we tested this). Without `--budget`, the start screen says
"budget: none (use --budget to set one)", not that the credit is your limit: cmon can't see
whether the organization has other credits.

## 2. Safety

**A guard blocks deleting commands.** A `PreToolUse` hook reads every command before it runs
and blocks the common ways to delete files or throw away changes:

- `rm`, `rmdir`, `unlink`, `shred`, `truncate`, `find -delete`, `rsync --delete`;
- `git clean`, `git rm`, `git reset --hard`, `git checkout -- file`, `git restore`,
  `git stash drop`, `git branch -D`;
- Python and Node one-liners that delete, and these commands behind `sudo`, `env`, `timeout`,
  `busybox` and other wrappers.

Claude is told to name the file, say why, and give you the command, so you delete it yourself.

- Why a hook: Anthropic's docs say a hook runs before the other permission checks, and its
  "deny" wins even when everything else would allow the command
  ([Agent SDK permissions](https://code.claude.com/docs/en/agent-sdk/permissions), read Fri
  Nov 27 2026). The docs name one exception, a plugin "mod"; cmon does not load your plugins.
- Why we needed it: the mode we used first (`acceptEdits`) approves `rm` inside your project
  without asking (same page).
- Its limit: a guard that reads commands misses some deletes (for example `> file`, or a delete
  inside a script, `package.json` or Makefile that a command runs), and it sometimes blocks a
  harmless command that only mentions deleting. So every other command still asks, unless you
  answered "always" for its program (below).

**Every command asks first.** In its default mode the agent runs commands it thinks are
read-only (`cat`, `echo`, `ls` and others) without asking. cmon's hook sends every command to
cmon's question instead, for every tool that runs commands (Bash, and PowerShell on Windows).
The whole command is shown, with control characters as codes, because a carriage return or an
escape code could redraw the line to look harmless. Line breaks stay, so a long command can
scroll off the top of the screen: for a command over 20 lines, the question says how many lines
it has and asks you to scroll up and read all of it.

**"Always" is per program.** Answering "always" allows that program (for example `git`), with
any arguments, until you quit, not every shell command. A command made of several parts needs
every program allowed.

- It never covers the deletes the guard catches: they stay blocked. Nor does it cover a command
  that reaches outside the project: your home folder (`~`, `~name`, `$HOME`, `$USERPROFILE`,
  `$env:USERPROFILE`, `%USERPROFILE%` or its full path), a parent folder (`..`), an absolute
  path outside the project (also one joined to an option or to `@`: `-o/tmp/x`,
  `@/etc/hosts`), a network share (`//host/share`), a link in the project that leads out, a web
  or network address (`https://...`, `file:///...`, `user@host:`, and for git
  `host.example:repo.git`), or settings outside the project (`git config`, `git -c`, and global
  installs: `npm -g`, `pnpm -g`, `yarn global`, `pipx`, `pip --user`, `uv tool`,
  `cargo install`, `go install`, `brew`). Such a command asks every time. Absolute paths inside
  the project are fine, also when the project is in your home folder. A word that starts with
  `/` but isn't a real place (`grep "/api/users"`, `sed '/^def/p'`) doesn't count, and neither
  does `/dev/null`. cmon reads the words the way the shell does, so a quoted path with a space
  (`"my docs/x"`) counts as one path, and a command whose quotes don't add up asks every time.
  It spots places by how the command is written, so it can miss a place reached another way:
  through a variable, a script, a wildcard in a link's path, `$'...'` quoting, or a `cd` into
  a link first.
- It is not offered when the program is unclear: run by its path (`./git` could be a program
  the project brought), with a variable set first, through a wrapper or a shell (`sudo`, `env`,
  `bash`, and on Windows `cmd`, `powershell`, `pwsh` and `wsl`), or with a redirection
  (`> file`). Nor for programs that run other programs (`find -exec`, `fd -x`), programs that
  talk to other computers (`curl`, `wget`, `ssh`, `scp`, `sftp`, `rsync`, `nc` and the like),
  or a command whose quoted text looks like more commands (`git commit -m "a; node b"` would
  otherwise offer "always" for `node`). Windows file names count as the program: `cmd.exe` is
  `cmd`, `git.exe` is `git`.
- Its limit: the check reads the command's text. It can't see where a script, a variable or a
  program's own settings lead. "Always" for `git` lets git run its hooks and the commands set in
  its config; "always" for `npm`, `make`, `pytest` or `python3` runs whatever the project's files
  say. Claude edits those files without asking (only `.git`, `.claude`, `.mcp.json`, `.vscode`
  and `.idea` ask), so check Claude's changes (`git diff`) before you answer "always" for such a
  program.
- Reads and searches outside the project, edits outside it, and edits to settings files ask
  every time: "always" is not offered for them, and "a" there allows only that one call.
  Otherwise one "always" would cover every later call of that tool, `~/.ssh` and `.git/hooks`
  included.
- For other tools (the web, skills), "always" allows that tool until you quit.

**One question at a time.** The agent can ask about two tool calls at once. cmon asks them one
after the other, so an answer always belongs to the question on the screen. Lines typed before
a question appears don't answer it: cmon drops them, and on macOS and Linux also a "y" typed
without Enter that is still waiting in the terminal, so nothing typed ahead can approve a
command or a project's setup.

**File edits inside your project run without asking.** Asking for each edit would make cmon
tiring to use, and git lets you undo. Edits outside the project folder, and edits to `.git`,
`.claude`, `.mcp.json`, `.vscode` and `.idea` at any depth and in any upper or lower case
(files that change how your tools behave), ask first. cmon checks both the path as written and
where it really leads, so `.claude` as a link to an ordinary folder still counts, and so does
an ordinary name that leads into `.git`, and the folder a linked `.claude` leads to
(`config/settings.json` when `.claude` is a link to `config`). A file in the project written
through a linked parent folder is judged by its place in the project. The hook forces that question even if a
settings file approved the edit in advance. The question shows the whole change, uncut and with
control characters as codes: the old and new text of an Edit, each change of a MultiEdit, the
new content of a Write, the new cell of a NotebookEdit, each with its line count. The one line
that matters (a hook, a task, an alias) can sit anywhere in a file.

**Reading and searching inside your project run without asking; anywhere else asks.**

- The first draft let Read, Glob and Grep run everywhere: an `allowed_tools` entry for a whole
  tool approves every call before cmon's own check runs (SDK source,
  `claude_agent_sdk/types.py`, checked Sat Nov 28 2026). Claude could have read `~/.ssh` or the
  key file without asking.
- On macOS and Linux the agent leaves out its Glob and Grep tools and searches with shell
  commands, which would all ask. cmon names the two tools in `allowed_tools` to bring them back,
  and the hook asks before any read or search outside the project. We checked this in a real
  run (Sun Nov 29 2026).

**The key folder.** Claude's file and search tools may not touch `~/.cmon`, a command that
names it is blocked, the commands Claude runs get an environment without the key, and the
agent's own settings deny reading or editing that folder.

- The hook denies any file or search tool call that names `~/.cmon` (in any case), or searches
  a folder that holds it, such as your home folder. These are checked by path. A shell command
  is denied only when its text names `.cmon`.
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` keeps the key out of commands and hooks; the agent keeps
  it for its own requests. Checked in a real run: a command saw no key (Sun Nov 29 2026).
- A deny rule (`Read(~/.cmon/**)`) in the agent's top settings layer also makes the agent check
  the instruction files it reads by itself.
- The limit: a shell command could still read the key file if you allow it. `cat ~/.c*/api_key`
  doesn't name `.cmon`, so it is not blocked. It asks, also after "always" (it names your home
  folder), and if you say yes, it reads the key. A command that gets there without naming your
  home folder doesn't ask once you have answered "always" for its programs: a script
  (`python3 script.py`), or `cd` with no folder (which goes to your home folder) followed by
  `cat .c*/api_key`.

**A downloaded project's own setup asks first.** Claude Code loads a project's
`.claude/settings.json` from the folder it starts in, and its skills, agents, commands,
workflows, output styles and routines from that folder, its parents and folders below it. The
parents go up to the top of the git repository; without git, up to your home folder (not
including it), or to the top of the disk outside your home folder. These can run commands
(hooks, helpers), approve tools, and change where requests go. In an Agent SDK session nothing
asks about them. So cmon looks in the same places first, names what it found, and asks.

- Without git, an earlier cmon checked only the start folder, but the agent goes on up to your
  home folder (we checked the bundled agent 2.1.332, Sun Nov 29 2026).
- `/new` looks again. If the setup changed (after you switch branches, say), cmon names it and
  asks again. It compares what the setup files contain, so a changed hook command or skill
  counts too, not only a new file. It promises nothing about changes during a conversation.
- Rules in a parent folder without git are treated like the `CLAUDE.md` files up there: only a
  link to your key makes cmon refuse them.
- It refuses outright, and carries on without the project's setup, when the settings set
  environment variables that send requests elsewhere or run commands behind your back
  (`ANTHROPIC_BASE_URL`, proxies, `NODE_OPTIONS`, `GIT_` variables and similar).
- It also refuses when an instruction file (`CLAUDE.md`, `AGENTS.md` or a rule) is a link to
  your key, or out of the project: the agent reads those files into the conversation by itself.
- Skills may not run shell commands while they load (`disableSkillShellExecution`), because
  those commands never pass the hook. Checked in a real run (Sun Nov 29 2026).
- It does not look inside `node_modules` or virtual environments.

**Only the project's own setup.** cmon loads the project's `CLAUDE.md` files, settings, rules,
skills and commands, not your personal Claude Code setup (`~/.claude`, plugins, MCP servers, the
effort level in your settings). Two reasons: everyone gets the cmon we tested, and a personal
setup can add many tokens to every new conversation. Two things still apply: organization
(managed) settings, and Claude Code variables exported in your shell (such as
`CLAUDE_CODE_EFFORT_LEVEL` or `MAX_THINKING_TOKENS`), because the agent gets your shell's
environment, apart from the four variables cmon removes (section 1) and the ones it sets
itself. Claude Code's auto memory would load too, so cmon turns it off
(`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`).

**No advisor tool.** In our runs the agent attached an "advisor" tool that runs on Opus and
reads the whole conversation at the advisor model's prices. cmon turns it off
(`CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1`).

**Starting in your home folder asks first.** cmon treats the folder it starts in as the
project, so in your home folder Claude could read and edit everything without asking.

**A key in the chat is not sent.** People paste keys by mistake. cmon spots the `sk-ant-`
pattern in messages and in answers to its questions, and refuses to send them.

## 3. Everyday use

**Ctrl+C stops the reply, not the program.** You lose nothing and the conversation goes on.
A second Ctrl+C during the same reply quits. Ctrl+C at the prompt quits. At a question before a
conversation starts (asking for the key or whether to save it, "Start here anyway?", "Pick it
up?", "Load it?"), it stops cmon, and nothing more is sent.

- A detail we had to solve: the terminal sends Ctrl+C to every process in the foreground
  group, and the agent's process quits on it, which ended the conversation. cmon starts that
  process in its own group and passes Ctrl+C on as an interrupt.
- That reaches into the SDK's internals. If a later SDK changes them, cmon still works, tells
  you that Ctrl+C will end the conversation, and points you to `/quit`.
- On Windows, Ctrl+C also makes cmon's keyboard reader see an end of input, which would end the
  conversation. cmon ignores an end of input that comes right after a Ctrl+C. Not tested on
  Windows yet.

**A paste is one message.** The terminal hands cmon a pasted block one line at a time. Sent one
by one, each line got its own paid reply: a pasted terminal log cost us about $0.75 in replies
like "Waiting.". Lines that arrive together now go as one message, after one more Enter: a paste
often ends without a newline, and its last line only arrives when you press Enter. The exception
is a paste of two lines without a line break at the end: the terminal holds back the unfinished
last line, so the first line arrives alone and goes alone. For an exact block, type `"""` on its
own line, paste, and type `"""` again.

**`@file` mentions are off** (`CLAUDE_CODE_DISABLE_FILE_MENTIONS=1`). An `@path` in a message
would attach that file before cmon's hook sees a read. Claude reads files through its tools
instead, which pass the hook.

**A used-up `--budget` stays used up.** Once the budget is spent, cmon sends nothing more, also
after `/new`.

**`--continue` shows before it spends, and works on a copy.** Picking up a conversation re-sends
all of it, which can cost real money.

- cmon finds the newest Claude Code conversation in the folder (not an earlier cmon chat or a
  `claude -p` run), shows its title, first message, size and a rough cost, and asks.
- The size comes from the last real reply; an error reply such as "you hit your limit" is
  skipped. The cost uses the model's price; for a model cmon has no price for, it shows only the
  size.
- It resumes a copy (`fork_session`). Claude Code may still have the conversation open, and two
  programs writing one conversation file lose messages.
- The agent counts the spend saved in the conversation as already spent; cmon subtracts it, so
  the cost it shows is only cmon's.
- A picked-up conversation keeps the system prompt it was started with, so cmon's note to Claude
  goes into your first message instead
  ([Modifying system prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts),
  read Sat Nov 28 2026).

**A short note for Claude about cost.** cmon adds one paragraph to the system prompt: work
efficiently, don't re-read files, keep replies short, and never delete. If the folder has a
`HANDOFF.md`, the note also tells Claude to read it first, but only when the project's setup is
loaded or the project has none. After a "no" to the setup, or when cmon refuses it, a file
someone else may have written is not presented to Claude as your handoff, and cmon says so. A
downloaded project without a setup of its own still gets that line, so if you didn't write its
`HANDOFF.md`, read it yourself first.

**Claude's multiple-choice questions work.** When Claude asks you to choose, cmon shows the
choices and sends back your answer (a number, or your own words).

**Rough cost after every reply.** The agent reports a running total; cmon shows each reply's
share and the total. These are estimates; the Console has the exact figures.

## 4. How it is built

**One file.** `cmon.py` is all of it, so you can read it in one sitting and copy it anywhere.

**Runs with uv or plain Python.** A header at the top (PEP 723) tells uv what to install. With
uv you need nothing else; uv even brings a suitable Python. The `cmon` command from the
[README](README.md#make-it-a-cmon-command) starts uv outside your project and passes the folder
you are in as `CMON_DIR`; cmon changes to that folder first thing. On macOS and Linux it is
this shell function, with uv's full path written in when you add it, so a program called `uv`
in a project folder can't run instead (on Windows, a `cmon.cmd` next to `uv.exe` does the same):

```sh
cmon() { CMON_DIR="$PWD" "/opt/homebrew/bin/uv" run --no-config --directory ~/tools cmon.py "$@"; }
```

`cmon.cmd` refuses a network folder (`\\server\share`): the Windows command prompt can't work
there and falls back to the Windows folder, which would become the project.

- Why: run in the project folder, `uv run` reads the project's `uv.toml` (and can read
  `[tool.uv]` in `pyproject.toml`), so a downloaded project could choose where the Agent SDK is
  downloaded from, or force a fresh download. And with an empty uv cache, uv runs a Python from
  the project's `.venv` folder while it looks for an interpreter, so the project's code would
  run before cmon can check anything. `--no-config` stops the first, and starting in `~/tools`
  stops the second (both checked with uv 0.11.7, Sun Nov 29 2026).
- What still applies: uv's environment variables (for example `UV_DEFAULT_INDEX` for a mirror),
  and a virtual environment you activated yourself (`VIRTUAL_ENV`). `--no-config` also skips
  your own `~/.config/uv/uv.toml`. Typing `uv run ~/tools/cmon.py` in the project still works,
  but then both problems above come back: uv reads the project's uv settings, and with an empty
  uv cache it can run the Python in the project's `.venv` folder.
- `python3 ~/tools/cmon.py` (Windows: `py $HOME\tools\cmon.py`) works too. With uv installed, it
  hands over to uv in the same way. It takes uv only from an absolute folder on your PATH, never
  from the current folder: on Windows, Python's `shutil.which` looks there first, so a `uv.exe`
  in a project could run. On macOS and Linux it replaces itself with the real cmon (through uv
  or `~/.cmon/venv`), so Ctrl+C works as in section 3; on Windows the Python that waits ignores
  Ctrl+C.
- Without uv, cmon sets up a private virtual environment in `~/.cmon/venv` once, and builds it
  afresh if its Python or pip is broken or can't start. Building afresh empties that folder
  first, so cmon checks before it uses the folder at all: it refuses when `~/.cmon/venv` is a
  link to somewhere else (it would empty the folder the link leads to, or install into another
  environment), and it only empties a broken environment that cmon made (it leaves a
  `made-by-cmon` file in it). Its setup steps run Python in isolated mode (`-I`) from
  `~/.cmon`: Python would otherwise import modules from the current folder, which may be a
  project you just downloaded. On Debian or Ubuntu without the `python3-venv` package, setup
  fails with a message to install it or to use uv.
- On Python 3.7 to 3.9 without uv, cmon says it needs 3.10 and prints the one-line uv install
  for your system. Python 3.6 and older stop with a SyntaxError before cmon can say anything:
  install uv first.

**A pinned SDK range.** cmon installs `claude-agent-sdk>=0.2.189,<0.3`. We tested 0.2.189;
later 0.2 releases are allowed but not yet tested. Each SDK release bundles a new version of
the agent, which can add behaviour (the advisor tool was one).

**Names.** The repository is `come-on-do-something`; the command is `cmon`. Anthropic's
branding guidelines for Agent SDK products do not permit "Claude Code" in a product's name
([Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview), read Fri Nov 27
2026). "Powered by Claude" style wording is allowed.

## 5. The grey area, stated plainly

Anthropic's help article (read Sat Nov 28 2026) says the monthly credits cover "claude -p and
the Claude Agent SDK when you run them yourself with an API key from your linked Claude Console
organization". Its FAQ also says "The credits are for building your own apps and agents on the
Claude Platform. They don't cover interactive Claude Code sessions or extra usage after you hit
your plan's limits." cmon is your own agent on the Agent SDK. The SDK runs Claude Code's engine,
and cmon uses Claude Code's system prompt; what differs is the billing, Agent SDK usage on your
own API key. In our tests it was billed that way. The README quotes all the relevant lines.
Anthropic can change its rules, so check the articles yourself.

## 6. Tested, and not tested

Tested with a real key on macOS (Fri Nov 27 to Sun Nov 29 2026, mostly on Haiku, about $0.17 in
all): the billing check, permission questions, the delete guard, reads and searches outside the
folder asking, Ctrl+C stopping a reply, `/quit`, `--continue` on a 259,000-token conversation
(working on a copy, $0.137), commands not seeing the key, skills not running shell commands,
and a project's skills asking first. Offline tests cover the guard, the chat loop and the other
checks listed in [tests/README.md](tests/README.md). They never start the real agent, so they
show what cmon does and passes on, not how the agent behaves.

Not tested yet:

- That the agent really keeps MCP servers, auto memory, `@file` mentions and the advisor tool
  off, and obeys the `~/.cmon` deny rules. cmon sets all of these; no test checks the agent
  side.
- cmon's own setup. The uv flags in the `cmon` command were checked with uv 0.11.7 and a
  stand-in script, and `CMON_DIR` with an offline test, but cmon has not started this way in a
  real run yet. The setup without uv (`~/.cmon/venv`), and its messages on a Python older than
  3.10 or without `python3-venv`, have no test.
- Windows and Linux: no real run yet. The offline tests are written for macOS and Linux, so the
  parts only Windows uses (`cmon.cmd`, Ctrl+C on Windows, finding `uv.exe`) have not run at all.
- What the guard misses. If you find a deleting command it lets through, please open an issue.
