# Setup, step by step

About 5 minutes, once. Menu names were checked on Sat Nov 28 2026 against Anthropic's help
article
[Monthly API credits for Max, Ultra, and Team plans](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans).
If a screen looks different, that article has the current steps.

**Tip:** do this while you still have Claude Code usage left, with Claude Code open next to you.
Ask it to go through these steps with you and to explain anything that looks different. Then
try cmon once on a project, so you know it before you need it.

## 1. Check your plan

- Monthly API credits come with **Max** ($100), **Ultra** ($200) and **Team** ($20 per
  Standard seat, $100 per Premium seat, $500 a month at most).
- Free, Pro and Enterprise get none.
- You must have been on the plan for **7 days** before you can claim them.
- Unused credit does not roll over: it expires at the end of each billing cycle.

## 2. Claim the credits (link a Console organization)

1. Sign in to [claude.ai](https://claude.ai) in a browser (not the phone app).
2. Open **Settings > Billing**. On a Team plan, the Owner or Primary Owner opens **Organization
   settings > Billing**.
3. In **API credits**, choose **Link organization**.
4. Pick the Console organization that gets the credits, or create a new one. You need the
   Owner, Admin or Billing role in that Console organization.
5. Read the credit terms and confirm.

Good to know:

- **A new, empty organization is the simplest choice.** An organization that already has
  purchased credits or auto-reload keeps spending after the monthly credit runs out.
- One plan links to one Console organization. You cannot change the link yourself later
  (support can), so pick carefully.
- Everyone with an API key in that organization shares the credit.
- **Team members who are not Owners:** ask an Owner to link the team's credits and to invite you
  to that Console organization with the **Developer** role. Anthropic's article
  [Claude Console roles and permissions](https://support.claude.com/en/articles/10186004)
  (read Sun Nov 29 2026) gives API key access to the Developer, Limited Developer and Admin
  roles. Then do step 3.

## 3. Create an API key

1. Sign in to [platform.claude.com](https://platform.claude.com) with the **same email** as
   claude.ai.
2. Check that the Console shows the organization you linked in step 2. A key from another
   organization does not use the credits.
3. Open **API keys** and click **Create key**. Name it `cmon`, pick an expiry date you are happy
   with, and set **Linked account** to yourself if the form asks. Choose one workspace for the
   key (for example the Default Workspace). Don't leave it without one: a key without a
   workspace needs an extra `anthropic-workspace-id` header on every request, and cmon doesn't
   send one.
4. Copy the key: the Console shows it only once. You will paste it into cmon in step 7.

These steps follow Anthropic's page
[Get your Claude API key](https://platform.claude.com/docs/en/get-api-key), read Sun Nov 29 2026.

## 4. Keep the credit as your limit

- **Do not add a card**, and leave **auto-reload off**. The help article says you don't need a
  card to claim or use the credit.
- Use an organization with **no other credits** (step 2). Then, when the monthly credit runs
  out, "API requests stop until your next monthly credits arrive". Nothing is charged to your
  plan.
- Organizations invoiced by Anthropic's sales team are billed as usual beyond the credits.
- Optional: set a **workspace spend limit** in the Console for a hard cap per workspace.

## 5. Install uv

uv runs cmon with the right Python and its one dependency. Run one of these, then open a new
terminal (in VS Code, restart VS Code):

- macOS or Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Other ways: `brew install uv` (Homebrew), `winget install --id=astral-sh.uv -e` (WinGet), or
  `wget -qO- https://astral.sh/uv/install.sh | sh` if you have no curl.

No uv? `python3 ~/tools/cmon.py` (Windows: `py $HOME\tools\cmon.py`) also works on Python 3.10
or newer. It sets itself up once in `~/.cmon/venv`. On Debian or Ubuntu, install `python3-venv`
first (`sudo apt install python3-venv`). On Python 3.7 to 3.9, cmon stops and says how to
install uv. Python 3.6 and older fail at once with a `SyntaxError`, so install uv first.

## 6. Download cmon and make the `cmon` command

1. Download `cmon.py` to `~/tools`, outside your projects. The commands are in the
   [README](README.md#quick-start).
2. Make the `cmon` command: see the [README](README.md#make-it-a-cmon-command). It starts uv in
   `~/tools`, outside your project, so a project's own uv settings are not used.
3. Open a new terminal and type `cmon --version` to check. The first time, this downloads about
   170 MB (the Agent SDK), once. On Windows without uv, type `py $HOME\tools\cmon.py --version`
   instead.

## 7. First run

1. Go to your project folder and type `cmon`.
2. If `cmon --version` didn't download it already, the first start downloads about 170 MB (the
   Agent SDK), once.
3. cmon shows a short version of these steps and asks for your key. Paste it: it stays hidden.
   (If the window can't hide what you type, cmon doesn't ask there: use a normal terminal, or
   set `CMON_API_KEY`.)
   If your shell already has a key in `ANTHROPIC_API_KEY`, cmon says so and shows its last 4
   characters. Pressing Enter then uses that key, but it may come from another Console
   organization than the one with your monthly credit. If you are not sure, paste the key from
   step 3.
4. Say yes to save it. cmon then shows its commands once (`/help` shows them again). The key
   goes to `~/.cmon/api_key`. On macOS and Linux only you can read that file. On Windows it is
   protected like the rest of your user folder; if others can log in as an administrator on that
   computer, use `CMON_API_KEY` for the session instead. Ctrl+C at this question stops cmon
   without saving the key.
5. cmon checks that it uses your API key, not your plan, before it sends anything. It cannot see
   which organization pays, so check step 3.

## Keep your key secret

- **Never paste it into a chat** with any AI: Claude, ChatGPT, or the cmon chat itself. cmon
  refuses to send a message or an answer that contains a key.
- Never put it in your project files or in git.
- Don't `export ANTHROPIC_API_KEY` in your shell profile. Your normal Claude Code may then bill
  the API instead of your plan (it asks once; `claude -p` always uses the key). cmon keeps its
  key in `~/.cmon/api_key` so this never happens.
- cmon looks for its key in this order: the `CMON_API_KEY` variable, then `~/.cmon/api_key`. If
  neither is there, it asks for one (step 7), even when `ANTHROPIC_API_KEY` is set in your
  shell.
- **If it leaks:** delete it on platform.claude.com (API keys), create a new one, and run
  `cmon --new-key`. If you use `CMON_API_KEY`, change that too.

## Troubleshooting

| You see | What to do |
| --- | --- |
| "the billing source is ..., not your API key" | cmon stopped before sending anything. Open a new terminal and try again. If it still stops, look for `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX`, `CLAUDE_CODE_USE_FOUNDRY`, `CLAUDE_CODE_USE_MANTLE`, `CLAUDE_CODE_USE_ANTHROPIC_AWS` or `CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD` in your environment and your shell profile: they send requests to another provider, so cmon stops while one is set. |
| "cmon ignores ANTHROPIC_BASE_URL from your shell" (or ANTHROPIC_UNIX_SOCKET) | Nothing to do. That setting points Claude Code at another server, such as another provider (DeepSeek or GLM, say) or a gateway. cmon removes it before its agent starts, so your key and messages go only to Anthropic. Your shell and your normal Claude Code keep it. |
| "There is no credit to pay for this" | The credit is used up (it comes back with your next monthly credit), not linked yet (step 2), or the key comes from an organization without the credit (step 3). |
| "The API key was refused" | The key was deleted, disabled, expired or mistyped. Run `cmon --new-key`. |
| "This API key is not scoped to a workspace" | The key has no workspace. Create a key for one workspace (step 3), then run `cmon --new-key`. |
| "That is a Claude subscription token" | You pasted a token from `claude setup-token`. That would use your plan. Create an API key (step 3). |
| The **Create key** button is disabled | Your role in that Console organization might not allow you to create keys. Ask an Admin of it for the **Developer** role (step 2). |
| "can't open file '.../cmon'" | You typed `python3 cmon` (Windows: `py cmon`). Make the `cmon` command (step 6), or give the full path: `python3 ~/tools/cmon.py` (Windows: `py $HOME\tools\cmon.py`). With uv installed, that also starts cmon through uv. |
| "defining function based on alias" (zsh) or "syntax error near unexpected token" (bash) when a terminal opens | Your shell profile still has an older `alias cmon=...` line, so the new `cmon` command doesn't load and the old one stays. Remove that line from `~/.zshrc` (or `~/.bashrc`), then open a new terminal. |
| The first `cmon` can't download the Agent SDK, and you set a package mirror in uv's own config file | The `cmon` command skips uv's config files, yours too. uv's environment variables still apply: set the mirror in `UV_DEFAULT_INDEX` instead. |
| "cmon needs Python 3.10 or newer" | Install uv (step 5) and make the `cmon` command (step 6). |
| A `SyntaxError` as soon as cmon starts | Your Python is 3.6 or older. Install uv (step 5) and make the `cmon` command (step 6). |
| "Setup failed" | Without uv, cmon sets itself up in `~/.cmon/venv`. On Debian or Ubuntu, install `python3-venv` first (`sudo apt install python3-venv`) and start cmon again: it rebuilds a broken `~/.cmon/venv` by itself. Or install uv (step 5) and make the `cmon` command (step 6). |
| "cmon won't load this project's Claude setup" | The project's settings change where requests go, or an instruction file links outside the project. cmon carries on without the project's setup. Check those files if it is your own project. |
| Ctrl+C ends the conversation | cmon could not set up its Ctrl+C handling with this SDK version. It still works; use `/quit` to exit. |

cmon is not tested on a real Windows machine yet. Windows on ARM: the SDK ships no ready-made
package for it (checked on PyPI on Fri Nov 27 2026), so setup may fail there.
