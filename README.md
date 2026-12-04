# Prisme

Prisme audits a code repository on three axes: accessibility, security and green IT.

Built for the onepoint x Epitech hackathon, 4 December 2026.

Each finding comes with its axis, the file and line, a severity (critical, major or minor), a fix, and references: RGAA 4.1.2 and WCAG 2.2, OWASP Top 10:2025 and CWE with a link to the relevant OWASP Cheat Sheet, the RWEB 115 eco-design best practices, RGESN, and an estimated EcoIndex grade per page.

```
python -m audit https://github.com/org/target-repo.git
```

The default backend is Claude Opus (high effort) through Claude Code, using a subscription rather than an API key. If Claude stops answering during an audit (quota, network, login), Prisme switches to a local Ollama model (qwen3.5:4b) and says so in the report. It can also use OpenAI-compatible APIs (Mammouth, the team's proxy, Meta Model API), alone or several in parallel, and it runs with no model at all (`--backend none`), using only the deterministic rules and tools.

## How it works

A 4-billion-parameter model on a laptop gets lost when given a whole repo, so Prisme is a hybrid pipeline. Deterministic rules and tools find what is certain first. The model then gets short tasks: one chunk of a file, one axis and a checklist of closed questions, with a JSON answer enforced by a schema. A verifier rejects any finding that does not match the code.

```mermaid
flowchart LR
    A[Target repo] --> B[1. Inventory]
    B --> C[2. Deterministic tools<br/>built-in rules, gitleaks, osv-scanner,<br/>semgrep, html-validate, creedengo]
    B --> D[3. Explorer agent<br/>bounded tool loop:<br/>list_dir, read_file, grep]
    D --> E[4. Auditor agents<br/>1 chunk x 1 axis x checklist<br/>+ definitions from other files<br/>JSON schema]
    C --> E
    E --> W[Whole-repo pass<br/>small repos: all files<br/>in one call per axis]
    W --> F[5. Verifier<br/>anchoring on the code,<br/>second opinion, severity clamp]
    F --> G[Fixer<br/>suggested patch]
    C --> H[6. Reporter<br/>REPORT.md, AUDIT.html, findings.json,<br/>findings.sarif, statement drafts]
    G --> H
    E -. every prompt and answer .-> I[runs/.../prompts.jsonl]
```

| Step | What it does |
|---|---|
| 1. Inventory | Lists files, their kind and size; spots minified code and dependency manifests. |
| 2. Tools | About 60 built-in rules and 5 external tools, all optional. A missing or failing tool never stops the audit. |
| 3. Explorer | The model walks the repo with 3 read-only tools confined to the repo, then summarises it and orders the files by priority. |
| 4. Auditors | One agent per axis on 150-line numbered chunks, given what the tools already found and the definitions the chunk calls in other files. A router only asks the checklist questions that apply to the chunk; a chunk with nothing to ask costs no call. |
| Whole-repo pass | When the code of an axis fits in the model's context (60,000 characters, less for a small local model), one more call per axis reads every file at once and looks only for problems that show across files. |
| 5. Verifier | Checks that the quoted code exists within 3 lines of the given line, asks the model for a second opinion that starts with the best argument against the finding (devil's advocate: valid, invalid, uncertain), and keeps the severity within one level of the rule's default. Confirmed model findings are then searched for in the other files (variant hunt). |
| Fixer | Suggests corrected code for major and critical findings, as a diff. The diff is applied to a copy of the repo and the rule runs again: "proven" if it no longer fires, "proposed" otherwise. |
| 6. Reporter | Grade per axis, top 10, quick wins, details, findings to confirm, coverage, footprint, method. SARIF for GitHub code scanning. An accessible HTML version of the report, and drafts of the accessibility and eco-design statements. |

**Multi-file context** (idea from vulnhuntr). A 150-line chunk is often not enough to judge a flaw, because access control or validation lives in another file. Prisme indexes the definitions in the repo (functions, methods, local imports, `app.use` middlewares) and attaches to each chunk, within 2,500 characters, the definitions it calls elsewhere. On NodeGoat, the routes chunk comes with `isLoggedInMiddleware` and `isAdminUserMiddleware` from `session.js` and the list of protections declared in the app. The model can also ask for up to 3 more definitions; it then gets one more call with them instead of guessing. No model call is needed to build this index.

**Coverage** (idea from ax-review). A report that does not say what it skipped gives a false sense of safety. Each report says how many files the rules, the tools and the model read, which files the model did not read or only partly read and why, what was skipped (minified files, dependency folders, test code), and how many elements were checked one by one.

**Coverage matrix.** One row per family of checks (images, contrast, forms, injection, dependencies, server settings, compression...) with its status: done, partial (a tool missing or failing), not applicable and why (no form, no server code in the repo), or not tested and why. "Not applicable" and "nothing found" are not the same thing, and the report says which one it is.

**Threat model.** A few facts are inferred from the code: static site or app with a server, number of routes, authentication, personal data collected by the forms. They are stated in the summary and move a severity by one level at most, with the reason on the finding: clear-text HTTP, cookies, TLS or weak hashes are raised when personal data goes through the app; findings in build or development tooling are lowered. Secrets are never adjusted.

**Proven patches.** Each patch is written to `reports/<repo>/patches/<id>.diff` (it applies with `git apply`). Prisme applies it to a copy of the repo, checks that the file still parses (Python, JSON, JavaScript with node), and runs the rule again. The report marks it "proven" only when the rule no longer fires; model findings have no rule to run again, so their patches stay "proposed".

**Variant hunt.** A flaw written once is often copied. Once the second opinion confirms a model finding, the same line is searched for in the other files (strings and numbers masked, same function called), and each match gets its own second opinion.

**Whole-repo pass.** Chunks miss what only shows when files are read together: a route without the check the other routes have, focus removed in a shared stylesheet, the same request sent by every page. On a small repo, the whole code of an axis is sent in one call, with the list of what the tools already found so that it is not repeated. The answer must name one of the files sent. On a bigger repo the pass is skipped and the coverage section says why.

**Statement drafts.** French sites are expected to publish an accessibility statement (RGAA, required for public bodies and large companies) and an eco-design statement (RGESN 2024). Prisme writes drafts of both in `reports/<repo>/statements/`, following the official templates: the failing RGAA criteria with their official titles, the RGESN criteria with findings, the estimated EcoIndex of each page, and the parts only the site owner knows left as fields to fill. The accessibility draft says that it cannot give a compliance rate: Prisme checks 24 of the 106 criteria, in part, and lists the others for a manual audit.

**AUDIT.html.** The report as one accessible HTML page with no script, web font or external file: skip link, ordered headings, tables with header cells and captions, native `<details>` sections that open with the keyboard, contrast of at least 7:1, dark mode and reduced motion respected. Prisme's own rules and html-validate find nothing on it.

**Docker and CI.** Dockerfiles are checked for unpinned base images, scripts piped from curl into a shell, remote `ADD`, a container left running as root, and package installs that keep caches. GitHub Actions workflows are checked for third-party actions not pinned to a commit, issue or pull request text pasted into a shell command, `pull_request_target` checking out the pull request's code, missing or `write-all` permissions, and secrets printed by a step.

**Fallback.** If Claude Code does not answer at startup, the audit starts on Ollama. During the audit, a quota or connection error, or three failures in a row, triggers the switch: the failed call is replayed on the local model and the audit carries on. The report header records the switch, and each finding keeps the name of the backend that produced it.

Safeguards:
- The audited code is treated as data. An instruction hidden in the repo ("ignore previous instructions") is reported as a prompt injection risk, not followed, including text hidden in invisible Unicode tag characters. Bidirectional control characters in code (Trojan Source, CVE-2021-42574) and zero-width characters are reported too.
- Secrets are masked in reports and prompts.
- A disk cache avoids paying twice for the same call.
- A time budget and a call cap bound the run.
- A tools-only report is written after step 2, so there is output even if the model fails.

## On real vulnerable projects

Prisme was tested on three deliberately vulnerable applications maintained by others (3 December, before the English translation).

| Project | Size | Tools only | With Claude Opus, high effort |
|---|---|---|---|
| OWASP NodeGoat (Express, MongoDB) | 92 files | 144 findings in 14 s | 190 findings kept, 6 to confirm, 4 rejected; 40 chunks read (cap), 105 calls, 16 min, about 34 Wh estimated |
| DVNA (Express, EJS, MySQL) | 7.6 MB | 33 findings in 15 s | not run |
| OWASP Juice Shop (Angular, Express) | 1,500 files | 332 findings in 41 s | not run |

NodeGoat documents its own flaws, one tutorial per OWASP Top 10 category plus ReDoS and SSRF. Prisme finds all of them:

| Flaw documented by NodeGoat | Found by |
|---|---|
| A1 Server-side code injection (`eval` on `req.body`) | built-in rule and semgrep |
| A1 NoSQL injection (`$where` built from the request) | built-in rule (in the DAO) and Opus (in the route that passes the parameter) |
| A1 Log injection | Opus |
| A2 Passwords stored and compared in clear text, session fixation, weak password policy, account enumeration | Opus |
| A3 XSS (template escaping disabled, badly encoded "website" field) | built-in rule and Opus |
| A4 Insecure direct object reference (allocations) | Opus |
| A5 Misconfiguration (no security headers, `x-powered-by`) | Opus |
| A6 Sensitive data (HTTP only, personal data in clear text) | Opus |
| A7 Missing access control (`/benefits` route without `isAdmin`) | Opus, thanks to the multi-file context: the routes chunk came with `isAdminUserMiddleware` from `session.js` |
| A8 CSRF (protection commented out) | Opus |
| A9 Vulnerable dependencies | osv-scanner |
| A10 Open redirect | Opus |
| ReDoS, SSRF | Opus (ReDoS) and semgrep (SSRF) |

Caveats: NodeGoat has comments next to some flaws that hint at the fix (for example "Fix for A7" right under the faulty route), so an unknown repo will be harder. With a cap of 40 chunks, the model read only part of the eligible files, starting with those the explorer ranked first; the Coverage section of the report lists the rest.

What these runs led us to fix (the first raw reports had 546 findings on Juice Shop):
- **Test code**: 40% of Juice Shop's raw findings were in tests, including 143 "secrets" that are fake credentials. Accessibility, green IT and http:// link findings are now dropped in tests, and security findings are lowered one level and grouped per file. The model no longer reads tests.
- **Templates**: EJS pages that include their header (`<% include ... %>`) are no longer flagged for a missing `<title>` or `<h1>`; `<%- include(...) %>` is no longer taken for XSS; Angular Material fields and `mat-*` components are recognised as labelled and keyboard accessible.
- **Text taken for code**: an `eval()` or SQL query quoted in a tutorial page is no longer flagged; only `<script>` blocks and template code count. `cipher.update(...)` is no longer taken for a SQL `UPDATE`.
- **Links**: a plain `<a href="http://...">` to another site is no longer flagged; only resources loaded over HTTP are.
- **New detections**: NoSQL injection (`$where`), XXE (`noent: true`), disabled template escaping, and 5 semgrep rules (eval on request data, NoSQL, SSRF, file path from the request, raw MongoDB filter).

## How the brief's resources are used

| Resource | Where it is used |
|---|---|
| RGAA | Each accessibility finding cites its RGAA 4.1.2 criterion. Draft accessibility statement with the official criterion titles. |
| WCAG 2.2 | Each accessibility finding cites its WCAG criterion. Two rules cover criteria new in 2.2: 2.5.8 target size (24 x 24 px) and 3.3.8 accessible authentication (paste blocked on a password field). |
| OWASP Top 10 | Each security finding cites its OWASP Top 10:2025 category and CWE. |
| OWASP Cheat Sheets | Each security finding links to the cheat sheet that explains the fix (e.g. SQL injection to "SQL Injection Prevention"). The link is also in the SARIF output, so it shows in GitHub's Security tab. |
| gitleaks | Run on the files and the whole git history, with secrets masked. |
| Semgrep | Run with our local rules only, no telemetry. |
| RGESN | Cited on green IT findings. Draft eco-design statement following the RGESN 2024 example. |
| RWEB 115 best practices (CNUMR) | Each green IT finding cites its RWEB sheet number. |
| EcoIndex | Estimated EcoIndex grade (A to G) for each HTML page, using the official formula and quantiles (checked against the tests of cnumr/ecoindex_python). It is computed from the source code without a browser, so it is a lower bound, and the report says so. |

## Footprint of the agent itself

An eco-design audit tool should measure what it uses. Each report ends with a "Footprint of this audit" section, also stored in `run.json` and in `reports/README.md`.

- **Measured**: duration, number of model calls, tokens sent and generated (as reported by Ollama or Claude Code), calls served from the cache, and the actual NVIDIA GPU power read every second with `nvidia-smi`.
- **Estimated**, with assumptions shown in the report and set in `config.toml` under `[footprint]`:
  - rest of the machine: 35 W for the duration of the audit;
  - one call to a remote model: 0.24 Wh and 0.03 g CO2e, the median Gemini prompt measured by Google (August 2025), since no figure is published for Claude; our calls are longer than the median, so this is probably an underestimate;
  - French electricity: 46.1 g CO2e/kWh (ADEME Base Empreinte, 2025 average mix).

Most findings come from rules and tools with no model call. On NodeGoat, a tools-only audit took 14 s, while the Opus audit made 105 calls for an estimated 34 Wh. A rerun with a warm cache costs a fraction of that. That is why tools run first and the model runs second, within a bounded budget. Claude Code also adds its own context to every call (about 6,000 tokens against under 1,000 for our prompt); calling Ollama directly with short prompts avoids that.

## Install

Only Python and a model backend are required. Every extra tool improves the report, but Prisme runs without it and the report says what was missing.

### Base

- Python 3.10 or later and Git. No required Python dependency: only the standard library is used (a small TOML reader stands in for `tomllib` on 3.10). If Pillow is installed (`pip install pillow`), the WebP saving of heavy images is measured instead of estimated.
- Node.js LTS, then `npm install` in this folder. This installs html-validate, ESLint and the creedengo eco-design plugin.

### Default backend: Claude Code

Install Claude Code, run `claude` once to log in, then check with `claude -p "say hello" --model opus`. Prisme calls it as `claude -p --model opus --effort high`, with no API key. Model and effort are set in `config.toml` under `[claude]`, or with `--model` and `--effort`.

### Fallback backend: Ollama with qwen3.5:4b

Used automatically if Claude stops answering, or directly with `--backend ollama`.

```
ollama pull qwen3.5:4b
python -m audit path/to/repo --backend ollama --max-tasks 6
```

With 8 GB of RAM, set `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_CONTEXT_LENGTH=8192` and `OLLAMA_KEEP_ALIVE=30m` before starting Ollama. `ollama ps` shows whether the model runs on the GPU, the CPU or both.

### OpenAI-compatible providers: Mammouth, the team proxy, Meta Model API

Any provider with an OpenAI-compatible chat API can be used. Three are declared in `config.toml` (`[providers.*]`): Mammouth AI, the team's VPS proxy and Meta Model API (Muse Spark). Keys are never written in the config: copy `.env.example` to `.env` (ignored by git) and fill in the keys you have.

```
cp .env.example .env            # then fill in MAMMOUTH_API_KEY, META_API_KEY...
python -m audit path/to/repo --backend meta
python -m audit path/to/repo --backend pool --fallback claude,ollama
```

- `--backend pool` sends the calls to every provider that has its key, in parallel; the least busy one takes the next call. A provider that fails 3 times in a row is skipped for a minute (circuit breaker), the others carry on.
- `--fallback` is a chain: when the backend stops answering, the next one takes over and the report says so.
- Calls run in parallel up to each provider's `max_concurrency` (`--workers` overrides it), for the auditors, the verifier and the fixer.
- Structured output: `response_format` with the JSON schema first, then plain JSON mode, then plain text if the provider refuses it. The answer is validated against the schema in every case.

The provider client, the pool and the circuit breaker are adapted from HoussemJEGUIRIM/Hakathon-Tuto-One-Point (MIT), rewritten with the standard library only.

### Security tools (recommended)

- **gitleaks** (secrets, including git history): from https://github.com/gitleaks/gitleaks/releases, binary copied to `bin/` or on the PATH.
- **osv-scanner** (vulnerable dependencies): from https://github.com/google/osv-scanner/releases, copied to `bin/`. Download the vulnerability database ahead of time so the audit does not depend on the network:
  ```
  bin/osv-scanner scan source -r --offline-vulnerabilities --download-offline-databases path/to/repo
  ```
- **semgrep**: `pipx install semgrep`. Only the local rules in `audit/rules/semgrep.yml` are used.

Check: `python -m audit path/to/repo --backend none` lists the tools it found and finishes in seconds.

## Usage

```
python -m audit <folder or git URL> [options]

  --backend claude               backend for the model agents (default: claude, see config.toml):
                                 claude, ollama, none, pool, or a provider (mammouth, proxy, meta)
  --model opus                   model (opus, sonnet, haiku for Claude; qwen3.5:4b for Ollama)
  --effort high                  Claude reasoning effort: low, medium, high, xhigh, max
  --fallback claude,ollama       fallback chain if the backend stops answering (default: ollama; none = off)
  --workers 4                    model calls in parallel (default: what the provider allows)
  --axes security,green          axes to audit (default: all 3)
  --max-tasks 40                 maximum number of auditor calls
  --budget 45                    time budget for the auditors, in minutes
  --deadline 16:30               local time by which the report must be final
  --report-every 5               rewrite the partial report every N minutes (0 = off)
  --no-explorer / --no-verify / --no-fix
  --name my-repo                 report folder name
```

A git URL is cloned into `targets/` (not versioned). Output:

- `reports/<repo>/REPORT.md`: the report to read. Line links point to GitHub when the target comes from there.
- `reports/<repo>/AUDIT.html`: the same report as an accessible HTML page.
- `reports/<repo>/patches/`: one `.diff` per suggested fix, to apply with `git apply`.
- `reports/<repo>/statements/`: drafts of the accessibility (RGAA) and eco-design (RGESN) statements.
- `reports/<repo>/findings.json` and `findings.sarif`: the same findings for machines. The SARIF file can be uploaded to GitHub code scanning.
- `reports/README.md`: one table with every audited repo.
- `runs/<repo>/<timestamp>/prompts.jsonl`: every prompt and answer of the agents.

### Deadline, partial reports and resume

- `--deadline 16:30` stops the auditors early enough to keep a few minutes for the verifier, the fixer and the report (`deadline_reserve_minutes`). Model findings that could not get a second opinion in time go to "To be confirmed".
- While the auditors run, `REPORT.md` is rewritten every 5 minutes with a "Partial report" banner, so there is always something to read.
- Ctrl+C writes the partial report and exits with code 130. Running the same command again resumes: answers already received come from the cache in `.cache/llm/`, so only the remaining chunks call the model.

All settings (model, chunk size, budgets, exclusions) are in `config.toml`.

An OpenCode setup with the same audit (one main agent that runs `python -m audit` and three read-only subagents, one per axis) is in [.opencode/](.opencode/README.md).

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest
```

The tests run in a few seconds with no model and no network. They use two small sites in `tests/fixtures/`: `site` has one planted problem per rule, `clean` is the same site fixed, where no rule may fire. The LLM layer is tested against a local fake OpenAI-compatible server (structured output fallback, circuit breaker, pool, fallback chain). The rules on invisible characters build their test files on the fly, so that no file with bidi characters is committed. The fixture's `package.json` is stored as `package.fixture.json` so that GitHub does not flag its deliberately outdated versions.

GitHub Actions (`.github/workflows/ci.yml`) runs pyflakes, the tests on Python 3.10 and 3.12, and a tools-only audit of the fixture site whose summary appears on the run page.

## Severity scale

- **Critical**: exploitable or blocking right away. Examples: committed secret, SQL or command injection, feature unusable with a keyboard.
- **Major**: real risk or significant barrier. Examples: XSS, vulnerable dependency, field without a label, 2 MB image.
- **Minor**: good practice not followed, limited impact.

Each rule has a default severity in `audit/references.py`. The model can move it by one level at most.

## Layout

```
audit/                 the agent
  __main__.py          orchestrator (6 steps)
  inventory.py         repo inventory
  references.py        rule catalogue: title, severity, references, fix
  rules/               deterministic rules (a11y, security, green, EcoIndex, CSS cascade, HTML, nginx,
                       Dockerfile and GitHub Actions, semgrep.yml)
  tools_ext.py         gitleaks, osv-scanner, semgrep, html-validate, creedengo
  llm/                 backends: Claude Code, Ollama, OpenAI-compatible providers, pool, fallback chain
                       (cache, log, JSON validation, retries, circuit breaker)
  agents/              explorer, auditors, verifier and fixer
  context.py           multi-file context: definition index, middlewares, on-request definitions
  coverage.py          what was read, by what, and what was skipped
  zones.py             test code handling
  footprint.py         footprint of the audit (GPU samples, tokens, estimates)
  prompts.py           prompts and JSON schemas
  report.py            REPORT.md, findings.json, findings.sarif, index
  html_report.py       AUDIT.html
  statements.py        accessibility and eco-design statement drafts
  proof.py             patches as diffs, re-checked on a copy of the repo
  threat.py            threat model and severity adjustments
  data/                offline table of vulnerable versions, RGAA criteria
reports/  runs/        generated reports and prompt logs
tests/                 pytest suite and fixture sites
.github/workflows/     CI: pyflakes, tests, tools-only audit
.opencode/             OpenCode mode
config.toml            settings (.env for provider keys, see .env.example)
```

## Known limits

- The built-in rules read HTML, CSS, JS/TS and Python with lenient regular expressions, not full parsers. Other languages are covered by the external tools and the model only.
- Contrast: the background comes from the same rule, or from the nearest ancestor with a background in the repo's HTML pages (static cascade, simple selectors only). Text over an image, a gradient or a positioned block is skipped rather than guessed.
- The multi-file context is regex-based (JS/TS and Python). A name defined in several places is not attached, to avoid attaching the wrong one.
- Green IT size savings are rough estimates, except for images when Pillow is installed (WebP at quality 80, measured).
- Dockerfiles and workflows are read line by line, not with a YAML or Dockerfile parser.
- The model can be wrong. Each finding states its source and confidence, and doubtful ones go to "To be confirmed" instead of being asserted.

## References and licences

- RGAA 4.1.2 (DINUM, Licence Ouverte 2.0) and WCAG 2.2 (W3C). The criterion titles in `audit/data/rgaa_criteria.json` come from the official `criteres.json` (DISIC/RGAA), Licence Ouverte 2.0.
- OWASP Top 10:2025, OWASP Cheat Sheet Series (CC BY-SA 4.0, linked, not copied) and CWE (MITRE).
- EcoIndex, GreenIT.fr / CNUMR (https://www.ecoindex.fr): formula and quantiles taken unchanged from cnumr/ecoindex_python (CC BY-NC-ND).
- RWEB, 115 web eco-design best practices, Collectif Conception Numérique Responsable (https://collectif.greenit.fr), CC BY-NC-ND 4.0. Only sheet numbers are cited.
- RGESN 2024 (ARCEP, ARCOM, DINUM, ADEME).
- The offline table of vulnerable versions (`audit/data/vulnerable_versions.json`) is adapted from HoussemJEGUIRIM/Hakathon-Tuto-One-Point (MIT).
- Pillow (MIT-CMU licence), optional, is imported only to measure the WebP saving.
- External tools are called as is and not redistributed: gitleaks (MIT), osv-scanner (Apache 2.0), semgrep CE (LGPL 2.1), html-validate (MIT), ESLint (MIT), creedengo (GPL 3.0).
