# Tests

All tests run offline: no Claude process, no network, no cost. They never touch your API key.
`test_guard.py` runs with a made-up home folder, so nothing in it points at your real key.

| Test | What it checks | Run |
| --- | --- | --- |
| `test_guard.py` | The delete guard: 48 commands it must block (wrappers such as `sudo`, `timeout` and `busybox`, and `find -exec sh -c`, included) and 22 it must allow; key checks; reads outside the folder; the key folder (case, searches that cover it, links to it); protected folders at any depth, also through links; what a downloaded project's setup brings (settings, env, skills, agents, workflows, output styles, parent folders also without git, links in instruction files, rules in a parent folder without git); a fingerprint of the setup files that changes when a hook command changes; the programs a command runs (Windows names such as `cmd.exe` and `git.exe` too; none for `find -exec`, `curl` or quoted text that looks like more commands); commands that name your home folder (also in Windows forms such as `%USERPROFILE%` and `$env:USERPROFILE`) or another place outside the project (also with the project inside your home folder, through a link, `git@host:`, `git config` or a global install), which "always" doesn't cover; the shell variables cmon removes (`ANTHROPIC_BASE_URL` and others); the change an edit question shows; finding uv only in absolute `PATH` folders, never in the current folder; the folder passed in `CMON_DIR`; the first run with `ANTHROPIC_API_KEY` in the shell (cmon still asks); `~/.cmon/venv` as a link, or a folder cmon didn't make, is never cleared; an unreadable `~/.cmon/api_key` (`CMON_API_KEY` still wins); a quoted path with a space, a `#` inside a word, and quotes that don't add up; control characters in questions | `python3 tests/test_guard.py` (skipped on Windows) |
| `test_chat.py` | The chat loop with a simulated agent, typed into through a pseudo-terminal, in 30 scenarios: Ctrl+C during a reply (once and twice), at a question and at the prompt; a key in a message or in an answer; a wrong billing source; `/new`; Ctrl+D, also at a question; the hook's answers for commands, edits, reads and the web; "always" per program, not for a program run by its path, and not for a command that reaches outside the project; "always" not offered for reads outside the project; an edit question outside the project showing the change; control characters in a command shown as codes; two questions at once, answered in the order they were asked; a typo in `/model` not ending the run; the command list, shown on the first run or by `/help` (the test can't tell which); a used-up `--budget` stopping new messages; a pasted block as one message; Claude's multiple-choice questions; skills; starting in the home folder; a project's setup asking or being refused; a `y` typed ahead not answering the project question; `/new` checking the project's setup again, also when only a hook's command changed; `HANDOFF.md` not used when the project's setup is not loaded, and used when the project has none; `--continue` with saved spend | `uv run --with "claude-agent-sdk>=0.2.189,<0.3" python tests/test_chat.py` |
| `test_continue.py` | `--continue` picks the newest Claude Code conversation (not a cmon one), shows its size and a rough cost (Haiku's higher price above 100K tokens, full model ids, no estimate for unknown models), skips an error reply when finding the size, reads saved spend (also far back in a big file with non-ASCII text), and labels `claude -p` runs, using made-up session files | `uv run --with "claude-agent-sdk>=0.2.189,<0.3" python tests/test_continue.py` |

The tests are written for macOS and Linux: `test_guard.py` uses POSIX paths and symlinks, and
`test_chat.py` needs a pseudo-terminal. Windows is not tested. Each `test_chat.py` scenario
waits up to 60 seconds for cmon's first prompt, since the first start can be slow while Python
imports the SDK.

`fake_agent.py` is the simulated agent that `test_chat.py` uses. `_load.py` loads `cmon.py`
without running it.

What these tests cannot show: how the real agent behaves, for example that it really keeps MCP
servers, auto memory, `@file` mentions and the advisor tool off, and obeys the `~/.cmon` deny
rules. cmon sets them, but no test checks the agent side. That needs a short real run with your
own key, which costs a little credit. Nor do the tests run cmon's own setup: starting through
uv, or building `~/.cmon/venv` without uv.
