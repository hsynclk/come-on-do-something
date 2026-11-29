"""--continue: picks the newest Claude Code conversation, not a cmon one, and
shows its size and a rough cost. Error replies (like "you hit your limit") are
skipped when finding the size, spend saved in the file is read, claude -p runs
are labelled, and models without a price get no estimate. Uses made-up session
files in a temporary folder. No network, no cost.

Run:  uv run --with "claude-agent-sdk>=0.2.189,<0.3" python tests/test_continue.py
"""
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

os.environ["CLAUDE_CONFIG_DIR"] = tempfile.mkdtemp()   # before the SDK reads it
from claude_agent_sdk import project_key_for_directory  # noqa: E402

from _load import load_cmon  # noqa: E402

m = load_cmon()


def make_session(project: Path, entrypoint: str, prompt: str, cached_tokens: int, age_s: int,
                 extra=(), raw=False):
    """raw: write non-ASCII text as it is (UTF-8), as Claude Code does."""
    folder = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / project_key_for_directory(project)
    folder.mkdir(parents=True, exist_ok=True)
    sid = str(uuid.uuid4())
    base = {"entrypoint": entrypoint, "sessionId": sid, "timestamp": "2026-11-27T10:00:00.000Z",
            "cwd": str(project)}
    lines = [
        {**base, "type": "user", "uuid": str(uuid.uuid4()), "parentUuid": None,
         "message": {"role": "user", "content": prompt}},
        {**base, "type": "assistant", "uuid": str(uuid.uuid4()),
         "message": {"role": "assistant", "content": [{"type": "text", "text": "ok"}],
                     "usage": {"input_tokens": 10, "cache_creation_input_tokens": 1000,
                               "cache_read_input_tokens": cached_tokens}}},
    ] + [{**base, **e} for e in extra]
    path = folder / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(line, ensure_ascii=not raw) for line in lines) + "\n",
                    encoding="utf-8")
    stamp = time.time() - age_s
    os.utime(path, (stamp, stamp))
    return sid


failures = []

# A folder with an older Claude Code conversation and a newer cmon one.
both = Path(tempfile.mkdtemp()).resolve()
claude_code = make_session(both, "cli", "Fix the login bug in auth.py", 150_000, 600)
make_session(both, "sdk-py", "a cmon chat", 5_000, 60)
info, kind, tokens, saved = m.find_session_to_continue(both)
if info.session_id != claude_code or kind != "claude-code":
    failures.append("did not pick the Claude Code conversation")
if tokens != 151_010:
    failures.append(f"wrong size: {tokens}")
text = m.describe_session(info, kind, tokens, "sonnet")
print(text)
if "151,010 tokens" not in text or "$0.38" not in text:
    failures.append("size or cost missing from the description")

# Haiku costs more once the prompt is over 100K tokens ($0.50 instead of $0.10 per million).
text = m.describe_session(info, kind, tokens, "haiku")
print(text)
if "$0.09" not in text:   # 151,010 x 0.50 x 1.25 / 1e6
    failures.append("haiku price above 100K tokens is wrong")

# A folder with only a cmon conversation.
only_cmon = Path(tempfile.mkdtemp()).resolve()
make_session(only_cmon, "sdk-py", "a cmon chat", 5_000, 60)
info, kind, tokens, saved = m.find_session_to_continue(only_cmon)
text = m.describe_session(info, kind, tokens, "opus")
print(text)
if kind != "cmon" or "earlier cmon chat" not in text:
    failures.append("did not warn that it is a cmon chat")
if "$0.00" not in m.describe_session(info, kind, tokens, "haiku"):   # 6,010 x 0.10 x 1.25 / 1e6
    failures.append("haiku price under 100K tokens is wrong")

# Right after a limit: the last reply is an error with no usage. The size still shows,
# and the spend Claude Code saved in the file is read.
limit_hit = Path(tempfile.mkdtemp()).resolve()
make_session(limit_hit, "claude-vscode", "Refactor the parser", 120_000, 30, extra=[
    {"type": "assistant", "uuid": str(uuid.uuid4()), "isApiErrorMessage": True,
     "message": {"role": "assistant", "model": "<synthetic>",
                 "content": [{"type": "text", "text": "You've hit your limit"}],
                 "usage": {"input_tokens": 0, "cache_creation_input_tokens": 0,
                           "cache_read_input_tokens": 0}}},
    {"type": "cost-state", "totalCostUSD": 3.85},
])
info, kind, tokens, saved = m.find_session_to_continue(limit_hit)
if tokens != 121_010:
    failures.append(f"size after a limit error is wrong: {tokens}")
if saved != 3.85:
    failures.append(f"saved spend not read: {saved}")

# Saved spend far back in a big file whose end is non-ASCII text: the last 256,000
# bytes are fewer characters than that, and the spend must still be found.
far_back = Path(tempfile.mkdtemp()).resolve()
make_session(far_back, "cli", "Translate the docs", 50_000, 30, raw=True, extra=[
    {"type": "cost-state", "totalCostUSD": 1.25},
    {"type": "user", "uuid": str(uuid.uuid4()), "message": {"role": "user", "content": "ü" * 200_000}},
])
info, kind, tokens, saved = m.find_session_to_continue(far_back)
if saved != 1.25:
    failures.append(f"saved spend far back in a big non-ASCII file not read: {saved}")

# claude -p runs are labelled as such, and a model without a price gets no estimate.
headless = Path(tempfile.mkdtemp()).resolve()
make_session(headless, "sdk-cli", "summarise the logs", 2_000, 30)
info, kind, tokens, saved = m.find_session_to_continue(headless)
text = m.describe_session(info, kind, tokens, "claude-mythos-9")
print(text)
if kind != "sdk" or "claude -p" not in text:
    failures.append("claude -p run not labelled")
if "no price for claude-mythos-9" not in text:
    failures.append("unknown model got an estimate")
if "$0.01" not in m.describe_session(info, kind, 10_000, "claude-haiku-4-5[1m]"):   # 10,000 x 1.00 x 1.25 / 1e6
    failures.append("full model id price is wrong")

# An empty folder.
if m.find_session_to_continue(Path(tempfile.mkdtemp()).resolve()) is not None:
    failures.append("found a conversation in an empty folder")

if failures:
    print("FAILED:\n  " + "\n  ".join(failures))
    sys.exit(1)
print("all passed")
