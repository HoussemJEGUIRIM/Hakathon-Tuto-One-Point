"""Rule catalogue: title, default severity, references and fix for every rule.

This is also the severity grid. An LLM may suggest another severity, but only one level away
from the default (see agents/verifier.py).

References checked on 2026-12-03:
- RGAA 4.1.2 (official criteres.json from DISIC/accessibilite.numerique.gouv.fr, 106 criteria) and the matching WCAG criteria;
- WCAG 2.2 (W3C, 2023), including 2.5.8 Target Size and 3.3.8 Accessible Authentication;
- OWASP Top 10:2025 and the OWASP Cheat Sheet Series (one fix sheet per security rule);
- RWEB, the "115 web eco-design best practices" (CNUMR / GreenIT.fr, 5th edition, CC BY-NC-ND):
  cited by id only, the licence does not allow modified titles;
- RGESN 2024 (criteria numbers taken from the RWEB sheets);
- EcoIndex (GreenIT.fr / CNUMR) and creedengo (green-code-initiative, GCI ids).
"""
from __future__ import annotations

R = {}


def rule(rid, axis, title, severity, refs, fix):
    R[rid] = {"axis": axis, "title": title, "severity": severity, "refs": refs, "fix": fix}


# ---------------------------------------------------------------- accessibility
A = "accessibility"
rule("a11y.img-alt", A, "Image without a text alternative", "major",
     ["RGAA 1.1", "WCAG 1.1.1 (A)"],
     "Add an alt attribute that conveys what the image means, or alt=\"\" if it is decorative.")
rule("a11y.img-alt-meaningless", A, "Image alt says nothing (file name or generic word)", "major",
     ["RGAA 1.3", "WCAG 1.1.1 (A)"],
     "Write what the image conveys in its context: the site name for a logo alone in a link, the text of an "
     "image of text, or alt=\"\" if the image is decorative or already named by the text next to it.")
rule("a11y.input-label", A, "Form field without a label", "major",
     ["RGAA 11.1", "WCAG 1.3.1, 3.3.2, 4.1.2 (A)"],
     "Associate a <label for=\"id\"> with the field (or use aria-label / aria-labelledby). A placeholder is not a label.")
rule("a11y.link-name", A, "Link without an accessible name", "major",
     ["RGAA 6.2", "WCAG 2.4.4 (A)"],
     "Give the link some text (or an alt on the image inside it, or an aria-label).")
rule("a11y.link-generic", A, "Vague link text", "minor",
     ["RGAA 6.1", "WCAG 2.4.4 (A)"],
     "Replace \"click here\" or \"read more\" with text that describes the destination.")
rule("a11y.button-name", A, "Button without an accessible name", "major",
     ["RGAA 11.9", "WCAG 4.1.2 (A)"],
     "Add visible text to the button or an aria-label describing the action.")
rule("a11y.heading-order", A, "Skipped heading level", "minor",
     ["RGAA 9.1", "WCAG 1.3.1 (A), 2.4.6 (AA)"],
     "Keep heading levels in order (h1, then h2, h3...) without skipping one.")
rule("a11y.heading-h1", A, "Page without a level-one heading", "minor",
     ["RGAA 9.1", "WCAG 1.3.1 (A)"],
     "Add a single <h1> that describes the main content of the page.")
rule("a11y.lang", A, "Page language not declared", "major",
     ["RGAA 8.3", "WCAG 3.1.1 (A)"],
     "Add a lang attribute on <html>, for example <html lang=\"en\">.")
rule("a11y.title", A, "Page without a <title>", "minor",
     ["RGAA 8.5", "WCAG 2.4.2 (A)"],
     "Add a meaningful <title> in the <head>.")
rule("a11y.iframe-title", A, "Iframe without a title", "minor",
     ["RGAA 2.1", "WCAG 4.1.2 (A)"],
     "Add a title attribute describing the frame content.")
rule("a11y.keyboard", A, "Clickable element not usable with a keyboard", "critical",
     ["RGAA 7.3", "WCAG 2.1.1 (A)"],
     "Replace it with a native <button type=\"button\">, or <a href> if it navigates: focus, Enter and Space "
     "and the role then come for free, with no ARIA or tabindex to add.")
rule("a11y.tabindex", A, "Positive tabindex (forced tab order)", "minor",
     ["RGAA 12.8", "WCAG 2.4.3 (A)"],
     "Remove tabindex values above 0 and follow the natural DOM order.")
rule("a11y.focus-visible", A, "Focus indicator removed", "major",
     ["RGAA 10.7", "WCAG 2.4.7 (AA)"],
     "Do not remove the outline without providing a visible :focus-visible style.")
rule("a11y.contrast", A, "Insufficient text contrast", "major",
     ["RGAA 3.2", "WCAG 1.4.3 (AA)"],
     "Reach a ratio of at least 4.5:1 (3:1 for large text).")
rule("a11y.zoom", A, "Zoom disabled by the viewport meta tag", "major",
     ["RGAA 10.4", "WCAG 1.4.4 (AA)"],
     "Remove user-scalable=no and maximum-scale=1 from the viewport meta tag.")
rule("a11y.autoplay", A, "Media playing automatically without controls", "major",
     ["RGAA 4.10", "RGAA 13.8", "WCAG 1.4.2 (A), 2.2.2 (A)"],
     "Remove autoplay, or add controls and start muted.")
rule("a11y.table-headers", A, "Data table without header cells", "major",
     ["RGAA 5.6", "WCAG 1.3.1 (A)"],
     "Mark the header row with <th scope=\"col\"> (row headers with <th scope=\"row\">) and add a <caption>.")
rule("a11y.autocomplete", A, "Personal data field without autocomplete", "minor",
     ["RGAA 11.13", "WCAG 1.3.5 (AA)"],
     "Add the matching autocomplete value (name, given-name, family-name, email, tel, street-address, "
     "postal-code, bday...) so browsers and assistive tools can fill the field in.")
rule("a11y.obsolete", A, "Obsolete moving element (marquee/blink)", "minor",
     ["RGAA 13.8", "WCAG 2.2.2 (A)"],
     "Replace it with static or user-controllable content.")
rule("a11y.html-validate", A, "Accessibility issue reported by html-validate", "minor",
     ["RGAA 8.2"], "Fix the markup according to the html-validate rule.")
rule("a11y.target-size", A, "Click target smaller than 24 x 24 px", "minor",
     ["WCAG 2.2 2.5.8 (AA)"],
     "Make buttons and links at least 24 x 24 px (min-width / min-height or padding), or space them out.")
rule("a11y.paste-blocked", A, "Paste blocked in a password field", "major",
     ["WCAG 2.2 3.3.8 (AA)"],
     "Allow paste and autofill (password managers): remove onpaste=\"return false\" and autocomplete=\"off\", "
     "use autocomplete=\"current-password\" or \"new-password\".")
rule("a11y.llm", A, "Accessibility issue (LLM review)", "minor", [], "")

# ---------------------------------------------------------------- security
S = "security"
rule("sec.secret", S, "Secret or API key committed", "critical",
     ["CWE-798"],
     "Revoke the secret now, remove it from the code and the git history, and load it from an environment variable or a vault.")
rule("sec.secret-file", S, "Sensitive file committed (.env, private key...)", "critical",
     ["CWE-538", "OWASP A02:2025 Security Misconfiguration"],
     "Remove the file from the repository and its history, add it to .gitignore and rotate the secrets it contained.")
rule("sec.sqli", S, "SQL injection (query built by concatenation)", "critical",
     ["CWE-89", "OWASP A05:2025 Injection"],
     "Use parameterised queries (?, $1, %s placeholders) instead of concatenating input.")
rule("sec.cmdi", S, "OS command injection", "critical",
     ["CWE-78", "OWASP A05:2025 Injection"],
     "Never pass user input to a shell: use execFile/spawn (or subprocess without shell=True) with a validated argument list.")
rule("sec.xss", S, "HTML injection / XSS", "major",
     ["CWE-79", "OWASP A05:2025 Injection"],
     "Use textContent (or the framework's escaping) instead of innerHTML / dangerouslySetInnerHTML / v-html; "
     "sanitise with DOMPurify if HTML is really needed.")
rule("sec.eval", S, "Dynamic code execution (eval / Function)", "major",
     ["CWE-95", "OWASP A05:2025 Injection"],
     "Remove eval / new Function; parse data with JSON.parse or a lookup table.")
rule("sec.nosqli", S, "NoSQL injection (MongoDB $where or operators from the request)", "critical",
     ["CWE-943", "OWASP A05:2025 Injection"],
     "Never build a $where clause or a MongoDB filter from user input: use typed filters ({ field: String(value) }) "
     "and reject keys starting with $ (express-mongo-sanitize).")
rule("sec.path-traversal", S, "File path built from user input", "critical",
     ["CWE-22", "OWASP A01:2025 Broken Access Control"],
     "Never open a path taken from the request: accept a file name from an allow list, or resolve the path "
     "(path.resolve) and check that it stays inside the expected directory.")
rule("sec.ssrf", S, "Server request to a user-supplied URL (SSRF)", "critical",
     ["CWE-918", "OWASP A01:2025 Broken Access Control"],
     "Do not fetch URLs taken from the request: allow-list domains, block internal addresses "
     "(127.0.0.1, 169.254.169.254, private ranges) and do not follow redirects.")
rule("sec.deserialization", S, "Unsafe deserialisation", "major",
     ["CWE-502", "OWASP A08:2025 Software or Data Integrity Failures"],
     "Use yaml.safe_load or JSON; never deserialise untrusted data (pickle, node-serialize).")
rule("sec.xxe", S, "XML parser resolves external entities (XXE)", "critical",
     ["CWE-611", "OWASP A02:2025 Security Misconfiguration"],
     "Disable external entity resolution (noent: false, resolve_entities=False, defusedxml in Python).")
rule("sec.sri", S, "CDN file loaded without integrity check (SRI)", "major",
     ["CWE-353", "OWASP A08:2025 Software or Data Integrity Failures"],
     "Add integrity=\"sha384-...\" and crossorigin=\"anonymous\" (the CDN gives the hash), or host the file yourself.")
rule("sec.dir-listing", S, "Directory listing enabled", "major",
     ["CWE-548", "OWASP A02:2025 Security Misconfiguration"],
     "Turn directory listing off (autoindex off in nginx, Options -Indexes in Apache).")
rule("sec.server-tokens", S, "Server version disclosed", "minor",
     ["CWE-200", "OWASP A02:2025 Security Misconfiguration"],
     "Hide the version (server_tokens off in nginx, ServerTokens Prod in Apache).")
rule("sec.no-https", S, "Site served over plain HTTP", "major",
     ["CWE-319", "OWASP A04:2025 Cryptographic Failures"],
     "Listen on 443 with TLS, redirect port 80 to HTTPS (return 301 https://$host$request_uri) and add "
     "Strict-Transport-Security.")
rule("sec.headers", S, "Security headers missing", "minor",
     ["CWE-693", "OWASP A02:2025 Security Misconfiguration"],
     "Add Content-Security-Policy, X-Content-Type-Options: nosniff, Referrer-Policy and frame-ancestors (or "
     "X-Frame-Options), plus Strict-Transport-Security once HTTPS is on.")
rule("sec.cors", S, "CORS open to every origin", "major",
     ["CWE-942", "OWASP A02:2025 Security Misconfiguration"],
     "Restrict Access-Control-Allow-Origin to a list of known origins.")
rule("sec.debug", S, "Debug mode enabled", "major",
     ["CWE-489", "OWASP A02:2025 Security Misconfiguration"],
     "Turn debug mode off in production (environment variable).")
rule("sec.tls", S, "TLS certificate verification disabled", "major",
     ["CWE-295", "OWASP A04:2025 Cryptographic Failures"],
     "Keep certificate verification on (no verify=False, no rejectUnauthorized: false).")
rule("sec.weak-hash", S, "Weak hash algorithm for passwords", "major",
     ["CWE-916", "OWASP A04:2025 Cryptographic Failures"],
     "Hash passwords with bcrypt, scrypt or Argon2 (salted), never MD5 or SHA-1.")
rule("sec.cookie", S, "Session cookie without security flags", "minor",
     ["CWE-1004", "CWE-614", "OWASP A02:2025 Security Misconfiguration"],
     "Set httpOnly, secure and sameSite on session cookies.")
rule("sec.http", S, "Unencrypted HTTP resource", "minor",
     ["CWE-319", "OWASP A04:2025 Cryptographic Failures"],
     "Use HTTPS for every external resource and API call.")
rule("sec.error-leak", S, "Internal error details sent to the client", "minor",
     ["CWE-209"],
     "Log the error on the server and return a generic message (no stack trace, no SQL).")
rule("sec.permissions", S, "Overly broad file permissions", "major",
     ["CWE-732", "OWASP A02:2025 Security Misconfiguration"],
     "Restrict permissions to what is needed (e.g. 640/750).")
rule("sec.dependency", S, "Vulnerable dependency", "major",
     ["OWASP A03:2025 Software Supply Chain Failures"],
     "Upgrade the dependency to a fixed version (see the advisory).")
rule("sec.dependency-pin", S, "Unpinned dependency version", "minor",
     ["OWASP A03:2025 Software Supply Chain Failures"],
     "Pin versions (no \"*\" or \"latest\") and commit the lock file.")
rule("sec.no-lockfile", S, "No dependency lock file", "minor",
     ["OWASP A03:2025 Software Supply Chain Failures"],
     "Commit package-lock.json, poetry.lock or pinned requirements for reproducible builds.")
rule("sec.prompt-injection", S, "Hidden instruction aimed at AI agents (prompt injection)", "major",
     ["OWASP Top 10 for LLM Applications: LLM01 Prompt Injection"],
     "Remove this text: it tries to manipulate AI tools that read the repository.")
rule("sec.invisible-unicode", S, "Invisible or bidirectional Unicode characters in code", "major",
     ["CVE-2021-42574 (Trojan Source)"],
     "Remove the characters (or escape them as \\u codes in strings); the code may read differently from what runs.")
rule("sec.docker-root", S, "Container runs as root", "major", ["CWE-250", "Docker build best practices"],
     "Create a user and add USER <name> in the final stage.")
rule("sec.docker-unpinned", S, "Base image not pinned", "minor",
     ["OWASP A03:2025 Software Supply Chain Failures", "Docker build best practices"],
     "Use a precise tag (node:22.11-alpine), or a digest (@sha256:...) for reproducible builds.")
rule("sec.docker-curl-pipe", S, "Remote script piped to a shell during the build", "major",
     ["CWE-494", "OWASP A08:2025 Software or Data Integrity Failures"],
     "Download the file, check its checksum (sha256sum -c), then run it; or install from a package manager.")
rule("sec.docker-add-url", S, "Remote file added without checksum", "minor", ["CWE-494", "Docker build best practices"],
     "Use ADD --checksum=sha256:... or download with curl and check the hash.")
rule("sec.ci-unpinned-action", S, "Third-party GitHub Action not pinned to a commit", "minor",
     ["OWASP Top 10 CI/CD Security Risks: CICD-SEC-3 Dependency Chain Abuse", "GitHub Actions security hardening"],
     "Pin the action to a full commit SHA (uses: owner/action@<40 hex> # v1.2.3).")
rule("sec.ci-injection", S, "Untrusted text in a CI shell command", "major",
     ["OWASP Top 10 CI/CD Security Risks: CICD-SEC-4 Poisoned Pipeline Execution", "CWE-78",
      "GitHub Actions security hardening"],
     "Pass the value through an environment variable (env: TITLE: ${{ github.event.issue.title }}) and use \"$TITLE\".")
rule("sec.ci-pwn-request", S, "pull_request_target checks out untrusted code", "critical",
     ["OWASP Top 10 CI/CD Security Risks: CICD-SEC-4 Poisoned Pipeline Execution", "GitHub Actions security hardening"],
     "Use the pull_request event for untrusted code, or do not check out the pull request head with secrets around.")
rule("sec.ci-permissions", S, "CI token with broad permissions", "minor",
     ["OWASP Top 10 CI/CD Security Risks: CICD-SEC-5 Insufficient PBAC", "GitHub Actions security hardening"],
     "Add permissions: contents: read at the top of the workflow and widen per job only where needed.")
rule("sec.ci-secret-echo", S, "Secret printed in the CI log", "major", ["CWE-532"],
     "Do not print secrets; pass them through env and to the tool that needs them.")
rule("sec.semgrep", S, "Dangerous pattern reported by Semgrep", "major", [], "See the Semgrep rule.")
rule("sec.llm", S, "Security issue (LLM review)", "major", [], "")

# Express application (lot B) and .gitignore (lot E5)
rule("sec.static-root", S, "Project folder served as static files", "major",
     ["CWE-552", "OWASP A01:2025 Broken Access Control"],
     "Serve only a dedicated folder (express.static(path.join(__dirname, \"public\"))) and move the public "
     "files into it; .env, the database and the server code must stay outside.")
rule("sec.secret-fallback", S, "Secret with a default value written in the code", "major",
     ["CWE-798", "CWE-1188", "OWASP A07:2025 Authentication Failures"],
     "Remove the default value: read the secret from the environment and stop the application at start-up "
     "when it is missing.")
rule("sec.csrf", S, "POST forms without CSRF protection", "major",
     ["CWE-352", "OWASP A01:2025 Broken Access Control"],
     "Add a CSRF token to every state-changing form (csrf-csrf, csrf-sync) and set sameSite: \"lax\" or "
     "\"strict\" on the session cookie.")
rule("sec.weak-random", S, "Predictable random value used for a secret", "major",
     ["CWE-338", "OWASP A04:2025 Cryptographic Failures"],
     "Draw tokens and codes with crypto.randomBytes / crypto.randomUUID (Node) or secrets (Python), never "
     "Math.random().")
rule("sec.env-not-ignored", S, ".env not excluded by .gitignore", "major",
     ["CWE-538", "OWASP A02:2025 Security Misconfiguration"],
     "Add .env to .gitignore, run git rm --cached .env, then rotate the secrets it held.")
rule("sec.session-fixation", S, "Session not regenerated at login", "major",
     ["CWE-384", "OWASP A07:2025 Authentication Failures"],
     "Call req.session.regenerate() after checking the password, then store the user in the new session.")
rule("sec.rate-limit", S, "Login or password route without attempt limit", "major",
     ["CWE-307", "OWASP A07:2025 Authentication Failures"],
     "Limit attempts per account and per IP on login and password routes (express-rate-limit, "
     "rate-limiter-flexible), with a growing delay.")
# Client calls and server routes (lot F2): reported "to confirm"
rule("sec.missing-endpoint", S, "Call to a route or page that does not exist", "major",
     ["CWE-1164", "OWASP A06:2025 Insecure Design"],
     "Declare the route the client calls (or fix the URL in the client), and add a test that requests it.")

# ---------------------------------------------------------------- green IT
G = "green"
rule("green.image-heavy", G, "Heavy image", "major",
     ["RWEB 0049", "RGESN 5.1", "RGESN 5.2"],
     "Compress the image and convert it to WebP/AVIF at the size it is actually displayed.")
rule("green.image-format", G, "Inefficient image format", "minor",
     ["RWEB 0049", "RGESN 5.1", "creedengo GCI31"],
     "Prefer WebP or AVIF (SVG for icons).")
rule("green.image-oversized", G, "Image larger than its display size", "minor",
     ["RWEB 0048", "RGESN 6.4"],
     "Serve the image at its display size (srcset/sizes for responsive layouts).")
rule("green.lazy", G, "Image loaded without lazy loading", "minor",
     ["RWEB 0051", "RGESN 6.5"],
     "Add loading=\"lazy\" to images and iframes below the fold.")
rule("green.gif", G, "Animated GIF", "minor",
     ["RWEB 0099", "RGESN 4.1"],
     "Replace it with a short video (MP4/WebM) without autoplay, or a still image.")
rule("green.autoplay", G, "Video or audio playing automatically", "major",
     ["RWEB 0106", "RGESN 4.1"],
     "Remove autoplay and add preload=\"none\": playback should start on user action.")
rule("green.fonts", G, "Too many downloaded fonts", "minor",
     ["RWEB 0032 (threshold: 2 fonts)", "RGESN 4.8"],
     "Limit to 2 fonts (ideally system fonts), as subsetted WOFF2.")
rule("green.heavy-dep", G, "Heavy dependency for little use", "minor",
     ["RWEB 0015", "RGESN 6.5"],
     "Use a lighter alternative or native APIs, or import only the functions you use.")
rule("green.import-all", G, "Whole library imported", "minor",
     ["RWEB 0015", "creedengo GCI9"],
     "Import only what you use (e.g. import debounce from 'lodash/debounce').")
rule("green.third-party", G, "Third-party social sharing script", "minor",
     ["RWEB 0059", "RGESN 2.10"],
     "Replace official widgets with plain share links (no third-party JavaScript).")
rule("green.analytics", G, "Several analytics tools", "minor",
     ["RWEB 0111 (threshold: 1)", "RGESN 1.6"],
     "Keep a single, lightweight, privacy-friendly analytics tool.")
rule("green.request-loop", G, "Network request inside a loop", "major",
     ["RWEB 0021", "RGESN 6.2", "RGESN 7.1"],
     "Batch the calls (bulk endpoint), cache them, or fetch the whole list in one request.")
rule("green.sql-loop", G, "SQL query inside a loop (N+1)", "major",
     ["RWEB 0065", "creedengo GCI72"],
     "Fetch the data in one query (JOIN, IN (...)) instead of one query per iteration.")
rule("green.polling", G, "Frequent polling", "minor",
     ["RWEB 0021", "RGESN 6.2"],
     "Poll less often, cache, or switch to server push (SSE/WebSocket).")
rule("green.animation", G, "Continuous CSS/JS animation", "minor",
     ["RWEB 0009 (threshold: 2 per page)", "creedengo GCI29"],
     "Remove infinite decorative animations and respect prefers-reduced-motion.")
rule("green.dom-access", G, "Same DOM element looked up repeatedly", "minor",
     ["creedengo GCI11", "RWEB 0057"],
     "Keep the element in a variable instead of querying it every time.")
rule("green.minify", G, "Resource served unminified", "minor",
     ["RWEB 0077", "RGESN 6.3"],
     "Minify at build time (esbuild, terser, cssnano) and serve the minified file.")
rule("green.media-heavy", G, "Heavy media file in the repository", "minor",
     ["RWEB 0107", "RGESN 5.3"],
     "Compress the media, host it outside the repository and load it on demand.")
rule("green.docker-image", G, "Container image carries unneeded packages", "minor", ["Docker build best practices"],
     "apt-get install --no-install-recommends, then rm -rf /var/lib/apt/lists/* in the same RUN; use a multi-stage "
     "build or a slim/alpine base.")
rule("green.cache", G, "Static assets served without HTTP caching", "minor",
     ["RWEB 0074", "RGESN 6.2"],
     "Set Cache-Control / maxAge on static assets.")
rule("green.compression", G, "Text resources served without compression", "minor",
     ["RWEB 0108"],
     "Turn on gzip or Brotli for HTML, CSS, JS, SVG and JSON (nginx: gzip on; gzip_types text/css "
     "application/javascript image/svg+xml application/json;).")
rule("green.select-star", G, "SELECT * query (unneeded data transferred)", "minor",
     ["RWEB 0017", "creedengo GCI74"],
     "Select only the columns you need and limit the number of rows.")
rule("green.style-batch", G, "Styles changed one property at a time", "minor",
     ["creedengo GCI12", "RWEB 0040"],
     "Group the changes in a CSS class (classList.add) to trigger a single layout recalculation.")
rule("green.creedengo", G, "creedengo eco-design rule", "minor", ["creedengo"], "See the creedengo rule.")
rule("green.ecoindex", G, "Page with a low estimated EcoIndex", "minor",
     ["EcoIndex (GreenIT.fr / CNUMR)", "RWEB 0047", "RGESN 6.1", "RGESN 4.9"],
     "Reduce the number of DOM elements, the number of requests (bundle, drop unneeded third parties) and the page "
     "weight (compressed images, lazy loading).")
rule("green.llm", G, "Eco-design issue (LLM review)", "minor", [], "")


# ---------------------------------------------------------------- OWASP Cheat Sheet Series
# One fix sheet per security rule (file names checked in the OWASP/CheatSheetSeries repository).
_CS = "https://cheatsheetseries.owasp.org/cheatsheets/"
CHEAT_SHEETS = {
    "sec.secret": "Secrets_Management", "sec.secret-file": "Secrets_Management",
    "sec.sqli": "SQL_Injection_Prevention", "sec.cmdi": "OS_Command_Injection_Defense",
    "sec.xss": "Cross_Site_Scripting_Prevention", "sec.eval": "Nodejs_Security",
    "sec.deserialization": "Deserialization", "sec.cors": "HTML5_Security",
    "sec.debug": "Error_Handling", "sec.error-leak": "Error_Handling",
    "sec.tls": "Transport_Layer_Security", "sec.http": "Transport_Layer_Security",
    "sec.weak-hash": "Password_Storage", "sec.cookie": "Session_Management",
    "sec.permissions": "Authorization", "sec.dependency": "Vulnerable_Dependency_Management",
    "sec.dependency-pin": "Software_Supply_Chain_Security", "sec.no-lockfile": "Software_Supply_Chain_Security",
    "sec.prompt-injection": "LLM_Prompt_Injection_Prevention",
    "sec.nosqli": "Injection_Prevention", "sec.path-traversal": "Path_Traversal_Prevention",
    "sec.ssrf": "Server_Side_Request_Forgery_Prevention", "sec.xxe": "XML_External_Entity_Prevention",
    "sec.sri": "Third_Party_Javascript_Management", "sec.headers": "HTTP_Headers",
    "sec.no-https": "Transport_Layer_Security", "sec.server-tokens": "HTTP_Headers",
    "sec.static-root": "Nodejs_Security", "sec.secret-fallback": "Secrets_Management",
    "sec.csrf": "Cross-Site_Request_Forgery_Prevention", "sec.weak-random": "Cryptographic_Storage",
    "sec.env-not-ignored": "Secrets_Management",
}
# LLM findings use a generic rule id: pick the sheet from their CWE / OWASP reference
_SHEETS_BY_REF = [("CWE-862", "Authorization"), ("A01", "Authorization"), ("CWE-22", "Path_Traversal_Prevention"),
                  ("CWE-209", "Error_Handling"), ("A02", "HTML5_Security"), ("SRI", "Third_Party_Javascript_Management")]


def cheat_sheet(rid: str, refs: list[str] | None = None, text: str = "") -> tuple[str, str] | None:
    """(title, url) of the OWASP cheat sheet explaining the fix, or None."""
    name = CHEAT_SHEETS.get(rid)
    if not name and rid.startswith("sec."):
        hay = " ".join(refs or []) + " " + text
        name = next((n for key, n in _SHEETS_BY_REF if key in hay), None)
    if not name:
        return None
    return name.replace("_", " ") + " Cheat Sheet", f"{_CS}{name}_Cheat_Sheet.html"


def get(rid: str) -> dict:
    if rid in R:
        return R[rid]
    prefix = rid.split(".")[0]
    return R.get(f"{prefix}.llm", R["a11y.llm"])


def rules_for_axis(axis: str) -> list[str]:
    return [k for k, v in R.items() if v["axis"] == axis and not k.endswith(".llm")]
