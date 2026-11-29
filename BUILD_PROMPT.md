# Build your own, with Claude Code

This repository was built step by step with Claude Code. Below is a prompt that guides Claude
Code to build a tool like cmon with you, from an empty folder. Use this repository as the
worked example: read it, compare, and do better.

The idea behind it: a vague prompt ("build me an agent") gets you something that looks done
and isn't. A guided one, one step at a time, gets you something you understand and can
trust.

## How to use it

1. Make an empty folder and open Claude Code in it.
2. Paste the prompt below.
3. Answer Claude's questions. Say "go" for each step only when you understand it.
4. Read [DESIGN.md](DESIGN.md) when you want to know why cmon does something its way.

## The prompt

```text
I want to build a small terminal coding agent with the Claude Agent SDK (Python). When Claude
Code hits my plan's usage limit, I type one command in the same folder and keep working on the
monthly API credits included with my plan. It must bill an API key, never my plan.

Use https://github.com/hsynclk/come-on-do-something as a reference example. Do not copy it
blindly: check every fact against Anthropic's current docs.

How we work:
- Plan first. Show me the plan in short steps. Wait for my "go" before each step.
- One small step at a time. After each step, tell me what changed and how to check it.
- Explain in plain words. I may not be a programmer.
- Check claims about billing, credits, the SDK and Anthropic's rules in the current docs or
  the SDK source, and name the source. Never assume.
- Never run anything that spends money without asking me first. Say what it does and roughly
  what it costs. Use the cheapest model for tests.
- Never ask me to paste my API key into this chat. If I do it by mistake, tell me to revoke it.
- Never export ANTHROPIC_API_KEY globally. Keep the key in one private file.
- Never delete files. Tell me which file and why, and I delete it.

Steps:
1. Facts. Read Anthropic's help article on monthly API credits and the Agent SDK docs. Tell
   me in five bullets what the credits cover, which plans get them, and what happens when
   they run out.
2. Smallest working version. One Python file that reads my key from a private file, starts
   the agent in this folder, and lets me chat. Nothing else yet.
3. Billing check. Make the program check who pays (the API key, not my plan) right after it
   connects, before it sends anything. Then help me run one tiny test on the cheapest model,
   and show me where to see the cost in the Console.
4. Safety. Ask me before every shell command, through a hook, because the agent runs
   "read-only" commands by itself. Add a guard that blocks commands that delete files or throw
   away changes, whatever the permission mode. Reading outside this folder must ask too, and no
   tool may touch the folder with my key. Show me tests that prove it works.
5. Comfort. Ctrl+C should stop the reply, not the program. Show the cost after each reply. A
   pasted block must go as one message. Add a way to pick up my last Claude Code conversation:
   show its size and a rough cost, ask me first, and work on a copy of it.
6. Strangers. Assume someone else runs this on their computer: a first-run guide for getting
   a key, clear errors for a wrong key, no credit, old Python, Windows. Only the project's
   own settings should load, not their personal add-ons, and a downloaded project's own setup
   (settings, hooks, skills) must ask before it loads.
7. Documents. A README, a setup guide, and a list of design choices with the reason for each.

Start with step 1.
```

## Lessons from building cmon

Things that surprised us, so they don't surprise you:

- The credits cover the Agent SDK and `claude -p` run with an API key, not interactive Claude
  Code. Never log Claude Code itself in with the API key.
- The SDK loads your personal Claude Code setup (plugins, hooks, MCP servers) unless you tell
  it not to. That changes behaviour and costs tokens.
- Telling the SDK not to load your setup doesn't cover your shell: the agent gets your whole
  environment. A Claude Code variable you exported (`CLAUDE_CODE_EFFORT_LEVEL`, say) still
  applies. `ANTHROPIC_BASE_URL`, which people set to use Claude Code with other providers or a
  gateway, sends your key and every message to that server, and the agent still reports your
  API key as the billing source. cmon removes it, and `ANTHROPIC_UNIX_SOCKET`, before the agent
  starts.
- The `acceptEdits` permission mode approves `rm` inside the project without asking.
- The agent runs as a separate process, and Ctrl+C in the terminal reaches it too, which
  ends the conversation. A launcher that starts your program and waits for it gets Ctrl+C as
  well, and Python's `subprocess.call` then kills what it started. On macOS and Linux, let the
  launcher replace itself with the program (`os.execve`). On Windows, which has no real exec,
  let it ignore Ctrl+C while it waits.
- Check who pays right after connecting. Checking after the first reply is too late. The check
  can't see which Console organization the key belongs to, so don't take an
  `ANTHROPIC_API_KEY` from the shell without asking: it may come from another organization than
  the one with the credit.
- Test with the cheapest model and tiny messages. Our whole billing test cost about $0.01.
- An `allowed_tools` entry for a whole tool (like `Read`) approves every call before your own
  permission check runs, for any path. cmon lists Glob and Grep there on purpose: on macOS and
  Linux the agent leaves them out otherwise and searches with shell commands, which would all
  ask. A `PreToolUse` hook that answers "ask" still sends searches outside the project to your
  question.
- In its default mode the agent runs commands it thinks are read-only (`cat`, `echo`, `ls`)
  without asking. A `PreToolUse` hook that answers "ask" sends them to your question.
- Don't let an "always" answer skip your other checks. In an earlier cmon, "always" for a file
  tool let every later call of that tool through, also outside the project and in settings
  folders. Now reads, searches and edits outside the project, and edits to settings files, ask
  every time.
- "Always" for a program covers it with any arguments. cmon still asks when a command reaches
  outside the project (`~`, `..`, an absolute path outside it, a link that leads out, a web or
  network address, `git config` or a global install), but it reads only the command's text: it
  can't see where a script or a variable leads. Don't offer "always" for programs that run
  other programs (`find -exec`) or talk to other computers (`curl`, `ssh`). And "always" for
  `npm`, `make` or `pytest` runs whatever the project's files say, and Claude edits those
  without asking.
- A downloaded project's `.claude/settings.json` can set environment variables that send your
  requests, and your key, to another server. Check a project's setup before loading it, in its
  parent folders too: without git, the agent loads skills, agents and commands from every
  parent folder up to your home folder. Check again before a new conversation, because a branch
  switch can change the setup.
- A downloaded project can also change how your program starts, before any of your checks
  run. In the project folder, `uv run` reads the project's `uv.toml` (or `[tool.uv]` in
  `pyproject.toml`), so the project can choose where the SDK is downloaded from, or force a
  fresh download. With an empty uv cache, uv can also run a Python from the project's `.venv`
  folder while it looks for an interpreter (we tested uv 0.11.7). cmon starts uv in its own
  folder (`~/tools`) with `--no-config`, and passes the project folder in `CMON_DIR`
  ([the `cmon` command](README.md#make-it-a-cmon-command)).
- On Windows, Python's `shutil.which` looks in the current folder first, so it can find a
  `uv.exe` that a project ships. Look for uv only in absolute `PATH` folders.
- Resume a copy (`fork_session`), not the original: Claude Code may still have it open.
- The agent can attach an advisor tool that reads the whole conversation at the advisor
  model's prices. `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` turns it off.
- The terminal hands a pasted block over one line at a time. Sent one by one, each line costs
  a reply.
- Haiku costs five times more per token once a prompt passes 100K tokens. Check the price
  list before you estimate.
