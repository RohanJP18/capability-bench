# Start Codex safely (Windows PowerShell 5.1)

Extract the ZIP into a **new, empty project directory** that you own. The archive has a single top-level folder `capability-bench-setup`. You may rename that folder `capability-bench`. Verify that `.agents` was extracted; some GUI views hide dot-prefixed directories. Do not merge into an existing project without reviewing conflicts.

From a new PowerShell window (adjust path to where you extracted it):

```powershell
Set-Location "$HOME\Downloads\capability-bench-setup"
Get-ChildItem -Force
Test-Path .\AGENTS.md
Test-Path .\.agents\skills\research-engineering-copilot\SKILL.md
codex --version
codex login status
git --version
python --version
uv --version
```

If `codex` is not on PATH, reopen PowerShell. Missing Python/uv/Git is an M0 blocker, not authorization to install automatically. `codex login status` only confirms authentication method; it does not establish API access or the exact account. Check your intended account via Codex/browser if necessary. Open Codex from the project root using `codex`. Keep normal sandbox and approval settings; do not enable unrestricted execution to save time. Codex's development model is not automatically an authorized evaluation endpoint.

## First message to paste into Codex

> Use the project-local `research-engineering-copilot` skill (read `.agents/skills/research-engineering-copilot/SKILL.md` directly if it is not discovered). Read `AGENTS.md`, `PROJECT_ROADMAP.md`, `docs/architecture/architecture_decisions.md`, `docs/development/implementation_milestones.md`, and the other relevant specifications. We are at M0, not implementation. Inspect the extracted folder and installed tool versions using read-only commands. Produce the pre-implementation review required by the skill, including proposed files, architecture/data flow, dependencies, complexity and bottlenecks where applicable, test plan, and any conflicts or blockers. Do not write or modify files, install packages, initialize Git, make paid calls, fetch an assessment, or proceed until I explicitly approve M0. No benchmark code yet. Stop after the report.

If your CLI supports explicit skill selection, you can invoke `$research-engineering-copilot` in addition to this prompt. Discovery and command availability depend on the installed version; direct reading is the fallback. OpenAI documents project skills under `.agents/skills/` and `SKILL.md` front matter; see [official CLI docs](https://developers.openai.com/api/reference/cli) and [skill guidance](https://developers.openai.com/plugins/build/skills). We have not run your local CLI.

## Approvals and handoff
After reading its actual proposal, approve only a specified milestone and scope, e.g. `APPROVE M0 as proposed, except ...` (if scope changes, request a revised proposal first). Approval to implement is not approval to commit, pay for inference, or advance. At completion request its postflight, inspect `git status --short`, `git diff --stat`, `git diff`, and untracked files. For staged changes also inspect `git diff --cached`. Request a commit only after acceptance. Paste the postflight or upload `docs/development/handoff.md` and relevant diffs to browser ChatGPT for review. Never paste API keys or private assessment content into public artifacts.

## Later live access
M1 includes read-only model-access planning and a small, separately authorized smoke test if credentials and a spending cap are available. Use your own permitted model provider credentials through environment variables; don't use a take-home credential or fetch an assessment. Do not store secrets in Markdown, configs, logs, or Git. No exact model IDs, prices, GPU or provider quotas are assumed. Full Spec Kit is deferred until the selected capability is confirmed.
