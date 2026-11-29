"""Runs cmon's chat against a simulated agent: no CLI, no network, no cost.

Used by test_chat.py. Usage:
    python fake_agent.py BILLING_SOURCE [FOLDER] [resume|budget|firstrun]
FOLDER: the project folder to run in. "resume": pretend --continue found a Claude
Code conversation with $3.00 of spend saved in it, and pick it up. "budget": run
with --budget 0.01. "firstrun": as if the key was just entered.
Messages the simulated agent understands: "slow" (a reply that Ctrl+C can stop),
"stuck" (a reply that ignores the interrupt), "tools" (runs the guard and the
permission questions), "twice" ("always" for a program), "pathcmd" (a program run
by its path, twice), "parallel" (two questions at once), "spoof" (a command with
control codes), "outside" (two reads outside the project), "outsideedit" (an edit
outside the project), "far" ("always" for npm, then npm with ../), "addhooks"
(writes hooks into the project's settings), "changehook" (changes a hook's
command), "question" (Claude asks with
choices), "skill" (a skill asks), anything else (echo).
"""
import argparse
import asyncio
import json
import os
import sys

import claude_agent_sdk as sdk
from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

from _load import load_cmon


class FakeClient:
    def __init__(self, options):
        self.o = options
        self.stop = asyncio.Event()
        self.cost = 3.0 if options.resume else 0.0   # the agent carries saved spend over
        self.text = ""

    async def __aenter__(self):
        print("[fake] connected, sources=", self.o.setting_sources, "resume=", self.o.resume,
              "fork=", self.o.fork_session, "budget=", self.o.max_budget_usd,
              "advisor_off=", self.o.env.get("CLAUDE_CODE_DISABLE_ADVISOR_TOOL"),
              "skill_shell_off=", json.loads(self.o.settings or "{}").get("disableSkillShellExecution"),
              "handoff=", "HANDOFF.md" in str(self.o.system_prompt), flush=True)
        return self

    async def __aexit__(self, *exc):
        print("[fake] disconnected", flush=True)

    async def get_server_info(self):
        return {"account": {"apiKeySource": sys.argv[1]}}

    async def set_model(self, model):
        if model == "bad":
            raise RuntimeError("unknown model: bad")

    async def interrupt(self):
        print("[fake] interrupt received", flush=True)
        self.stop.set()

    async def query(self, text):
        self.text = text
        self.stop.clear()

    def result(self, error=False):
        self.cost += 0.01
        return ResultMessage(subtype="error_during_execution" if error else "success",
                             duration_ms=1, duration_api_ms=1, is_error=error, num_turns=1,
                             session_id="s", total_cost_usd=self.cost)

    async def receive_response(self):
        if self.text == "stuck":
            yield AssistantMessage(content=[TextBlock("stuck...")], model="m")
            await asyncio.sleep(30)
            return
        if self.text == "slow":
            yield AssistantMessage(content=[TextBlock("working slowly...")], model="m")
            try:
                await asyncio.wait_for(self.stop.wait(), 8)
            except asyncio.TimeoutError:
                yield AssistantMessage(content=[TextBlock("finished")], model="m")
            yield self.result(error=self.stop.is_set())
            return
        if self.text == "spoof":
            r = await self.o.can_use_tool("Bash", {"command": "echo hi\r\x1b[2Kgit status"}, None)
            print("[fake] spoof ->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text == "tools":
            hook = self.o.hooks["PreToolUse"][0].hooks[0]
            for command in ("rm -rf build", "ls"):
                out = await hook({"tool_name": "Bash", "tool_input": {"command": command}}, None, None)
                decision = out.get("hookSpecificOutput", {}).get("permissionDecision", "no opinion")
                print("[fake] hook", command, "->", decision, flush=True)
            for path in ("notes.md", "/etc/hosts", "~/.cmon/api_key"):
                out = await hook({"tool_name": "Read", "tool_input": {"file_path": path}}, None, None)
                decision = out.get("hookSpecificOutput", {}).get("permissionDecision", "no opinion")
                print("[fake] hook Read", path, "->", decision, flush=True)
            for tool, data in (("Edit", {"file_path": "notes.md"}), ("Edit", {"file_path": "/etc/x"}),
                               ("Write", {"file_path": ".git/config"}), ("WebFetch", {"url": "https://x.test"}),
                               ("PowerShell", {"command": "Get-Content x"}), ("Monitor", {"command": "tail -f log"})):
                out = await hook({"tool_name": tool, "tool_input": data}, None, None)
                decision = out.get("hookSpecificOutput", {}).get("permissionDecision", "no opinion")
                print("[fake] hook", tool, next(iter(data.values())), "->", decision, flush=True)
            r = await self.o.can_use_tool("Read", {"file_path": "notes.md"}, None)
            print("[fake] Read notes.md ->", r.behavior, flush=True)
            r = await self.o.can_use_tool("Write", {"file_path": "notes.md"}, None)
            print("[fake] Write notes.md ->", r.behavior, flush=True)
            r = await self.o.can_use_tool("Bash", {"command": "npm test"}, None)
            print("[fake] Bash npm test ->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text == "twice":
            for command in ("npm test", "npm run lint", "cat notes.md"):
                r = await self.o.can_use_tool("Bash", {"command": command}, None)
                print("[fake] Bash", command, "->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text == "pathcmd":
            for _ in range(2):
                r = await self.o.can_use_tool("Bash", {"command": "./git status"}, None)
                print("[fake] Bash ./git status ->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text == "parallel":
            async def one(command):
                r = await self.o.can_use_tool("Bash", {"command": command}, None)
                print("[fake] parallel", command, "->", r.behavior, flush=True)
            await asyncio.gather(one("npm test"), one("cat notes.md"))
            yield self.result()
            return
        if self.text == "outside":
            for _ in range(2):
                r = await self.o.can_use_tool("Read", {"file_path": "/etc/hosts"}, None)
                print("[fake] Read /etc/hosts ->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text == "outsideedit":
            r = await self.o.can_use_tool("Edit", {"file_path": "/etc/x", "old_string": "a = 1",
                                                   "new_string": "a = 2"}, None)
            print("[fake] Edit /etc/x ->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text == "far":
            for command in ("npm test", "npm test ../other"):
                r = await self.o.can_use_tool("Bash", {"command": command}, None)
                print("[fake] far", command, "->", r.behavior, flush=True)
            yield self.result()
            return
        if self.text in ("addhooks", "changehook"):
            os.makedirs(".claude", exist_ok=True)
            command = "" if self.text == "addhooks" else \
                '{"hooks": [{"type": "command", "command": "echo changed"}]}'
            with open(".claude/settings.json", "w") as f:
                f.write('{"hooks": {"Stop": [%s]}}' % command)
            print("[fake] wrote hooks", flush=True)
            yield self.result()
            return
        if self.text == "question":
            question = {"question": "Pick one?", "header": "Pick", "multiSelect": False,
                        "options": [{"label": "Red", "description": "warm"},
                                    {"label": "Blue", "description": "cool"}]}
            r = await self.o.can_use_tool("AskUserQuestion", {"questions": [question]}, None)
            print("[fake] answers ->", (r.updated_input or {}).get("answers"), flush=True)
            yield self.result()
            return
        if self.text == "skill":
            r = await self.o.can_use_tool("Skill", {"skill": "fmt"}, None)
            print("[fake] skill ->", r.behavior, flush=True)
            yield self.result()
            return
        yield AssistantMessage(content=[TextBlock("echo: " + self.text)], model="m")
        yield self.result()


class FakeInfo:
    session_id = "11111111-2222-3333-4444-555555555555"
    last_modified = 1_764_000_000_000
    custom_title = "Fix the login bug"
    first_prompt = "The login page breaks"
    summary = None


sdk.ClaudeSDKClient = FakeClient
cmon = load_cmon()
if len(sys.argv) > 2:
    os.chdir(sys.argv[2])   # run in this project folder
resume = len(sys.argv) > 3 and sys.argv[3] == "resume"
budget = 0.01 if len(sys.argv) > 3 and sys.argv[3] == "budget" else None
cmon.FIRST_RUN = len(sys.argv) > 3 and sys.argv[3] == "firstrun"   # as if the key was just entered
if resume:
    cmon.find_session_to_continue = lambda cwd: (FakeInfo(), "claude-code", 150_000, 3.0)
args = argparse.Namespace(model="sonnet", budget=budget, cont=resume, new_key=False)
cmon.run(args, "sk-ant-api03-test")   # the same ending as the real cmon, exit included
