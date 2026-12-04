# OpenCode mode (optional)

The core of the agent is the Python orchestrator (`python -m audit`). This folder lets you drive the same
audit from OpenCode, the harness suggested in the brief, with read-only agents.

1. Copy the `opencode.json` from the brief's getting-started guide to the project root
   (Ollama provider on `http://127.0.0.1:11434/v1`, timeouts off, `reasoning_effort: none`).
2. Run `opencode` at the root of this repo, pick the **audit** agent and ask:
   "Audit the folder targets/<name>".

Agent format: https://opencode.ai/docs/agents/ (v2: `.opencode/agents/` folder, `permissions` as a list of
action / resource / effect).

With qwen3.5:4b and no GPU, OpenCode's first answer can take more than 5 minutes (its system prompt is over
10,000 tokens). That is why the Python orchestrator calls Ollama directly with short prompts.
