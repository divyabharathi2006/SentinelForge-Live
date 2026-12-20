# SentinelForge X

**Intelligence Beyond Detection. Security Beyond Automation.**

A local, defensive dependency advisory review application. No bundled fake findings, fabricated benchmark results, or event playback. This is a narrower live implementation, **not** a production-ready autonomous source-code vulnerability scanner or auto-patching platform.

## Features

- FastAPI API, Next.js dashboard, live WebSocket events and account-scoped case history.
- Upload supported manifests, lockfiles, SBOMs, source files, project folders or bounded ZIP archives for recursive discovery. Dependency parsing, advisory matching, local source checks and configuration review run as independent stages, so unresolved or malformed manifests do not block other checks. OSV checks are limited to 500 resolved dependencies per assessment; additional dependencies are reported as deferred, not clean. Requests are batched when the OSV client supports it.
- Case history and a vulnerability explorer showing retained advisory matches and compact assessment summaries.
- Static source-import discovery builds a temporary package inventory and technology fingerprint, then merges import evidence with manifest and lockfile declarations. Standard-library/local imports, ambiguous mappings, unresolved identities and packages without an observed direct import remain distinct; import evidence does not prove runtime use. The live inventory displays up to 2,000 rows and explicitly reports when additional records are omitted; summary counts include all analyzed evidence.
- Live CVE keyword search through NVD and direct CVE/GHSA lookups from NVD/GitHub.
- Bootstrap administrator, admin-created standard accounts, role-protected admin overview and encrypted AI provider configuration. Supported OpenAI-compatible endpoints: OpenAI, Gemini, Groq and local Ollama.
- Authorized passive website checks, actual backend RSS/CPU telemetry and persisted account audit events.
- No fake findings, generated benchmark results, source-code execution, exploit testing, or fabricated security scores.
- Responsive dashboard navigation, Ctrl/Cmd+K workspace search, and persisted system/light/dark themes.
- Optional, lazy-loaded visual effects respect reduced-motion and device constraints; visualizations use retained case and vulnerability data only.

## Windows setup

Install Python 3.11/3.12 and Node.js compatible with Next.js 16 (Node 22 recommended). Open two PowerShell terminals in the extracted folder.

Backend:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SENTINEL_WORKSPACE_KEY = ( .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))" )
$securePassword = Read-Host "Initial administrator password" -AsSecureString
$env:ADMIN_INITIAL_PASSWORD = [Net.NetworkCredential]::new("", $securePassword).Password
$env:AI_CREDENTIALS_KEY = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
$env:SENTINEL_ENV = "development"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend in second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:3000 and sign in as `admindivya` using the initial password. The administrator must change it at first login. The workspace key remains an API compatibility credential; it is not the dashboard login.

Signed-in users are automatically logged out after 15 minutes without keyboard, pointer, touch, or scroll activity. The timeout is enforced by the backend as well as the dashboard; normal background status polling does not extend it.

Keep the `AI_CREDENTIALS_KEY` value private and unchanged across backend restarts. Store it in a protected environment/secret manager; if it is lost, encrypted provider credentials cannot be decrypted. API keys are entered through the administrator panel and are never returned by the API.

## Dashboard visuals

The frontend includes Motion, GSAP, Three.js, OGL, Anime.js, Lenis, PixiJS, Matter.js, and Lottie for page transitions, optional ambient visuals, progress feedback, and data-backed charts. Heavy canvas effects are loaded only when their UI is used and are disabled on reduced-motion, touch, low-power, or data-saving devices where appropriate. CSS visualizations remain available as fallbacks. Rive is installed but its visual is deferred until an animation asset is supplied; set `NEXT_PUBLIC_RIVE_ASSET_URL` to a Rive file served by the frontend (for example `/rive/brand.riv`) to enable it. Do not place credentials or private project data in public assets.

## Use

1. Upload a project you own or are authorized to review. Choose files, a project folder, or a ZIP; folder-relative paths are preserved. A dependency manifest is optional. When none is found, the UI reports “No dependency manifest detected. Source assessment will continue.”
2. Dependency discovery currently recognizes:
   - **Python:** `requirements*.txt` (PEP 508 constraints, extras, markers, comments and relative `-r`/`-c` references), `pyproject.toml`, `setup.cfg`, static literal declarations in `setup.py`, `Pipfile`, `Pipfile.lock`, `poetry.lock`, `uv.lock`, `pylock.toml`, and `environment.yml`/`.yaml`. Python lockfile versions take precedence over declarations in the same project directory. Conda entries are identified but are not queried against PyPI OSV records; pip entries are supported. Dynamic setup/Conan code is never executed.
   - **JavaScript:** `package.json`, npm lockfiles, `yarn.lock`, and `pnpm-lock.yaml`.
   - **Java and .NET:** Maven POM files, Gradle declarations/lockfiles, `.csproj`/`.props`, `packages.lock.json`, and `project.assets.json`.
   - **PHP, Ruby, Rust, Go, Dart, Swift and Elixir:** Composer manifests/locks, Gemfiles/locks, Cargo manifests/locks, `go.mod`/`go.sum`, pubspec manifests/locks, Swift package manifests/resolved files, and Mix files.
   - **C/C++ and SBOMs:** Conan/vcpkg manifests and supported CycloneDX/SPDX inputs are discovered. Conan and vcpkg do not currently have a verified OSV ecosystem mapping, so they are not reported as advisory-clean.
3. Exact versions declared in manifests are marked as **potential** advisory matches because a declaration alone does not prove installation. Versions obtained from supported lock metadata can be reported as confirmed version matches. Ranges, URL/VCS dependencies, missing or malformed lock data and unsupported formats remain unresolved; the scanner does not choose “latest” versions. OSV failures are explicitly marked unavailable and may be retried while the temporary assessment details remain available.
4. Static import parsing is available for Python, JavaScript/TypeScript, Java/Kotlin, C/C++, C#, PHP, Go, Rust, Ruby, Dart and Swift. Python imports use AST parsing; other language parsers are bounded source-text parsers. Distribution identity is inferred only for supported mappings; unresolved namespaces/headers are not treated as verified package identities. Technology fingerprints show the source or manifest evidence used. Local security checks currently flag possible hard-coded credentials, dynamic code execution, unsafe deserialization/YAML loading, shell execution with shell mode enabled, risky HTML insertion/JavaScript URLs, disabled TLS certificate verification, and weak MD5/SHA-1 use in common Python, JavaScript/TypeScript, Java, C#, Go, PHP, Ruby, Rust, Swift, Kotlin, Scala, C/C++, Dart, Lua, Perl, Elixir, Erlang, Haskell, HTML, CSS, SQL, and shell source files. Configuration checks cover selected Docker and GitHub Actions settings. These heuristic checks can produce false positives and are not an exhaustive code audit or a substitute for language-aware static analysis.
5. Uploads are treated as untrusted data. The service does not extract archives to disk or execute submitted files. Uploads are capped at 5 MiB, individual supported files at 2 MiB, ZIP content at 10 MiB uncompressed and 500 entries. ZIP traversal paths and symbolic links are rejected; nested archives are skipped. Generated directories including `.git`, `node_modules`, `.venv`, `__pycache__`, `dist`, `build`, and `target` are excluded.
6. Review stage statuses, discovery counts, warnings, unresolved declarations, the live Project inventory, and findings. OSV receives resolved package names and versions only; source contents are processed locally and are not sent to advisory or AI services automatically. Public package-registry metadata is disabled by default; the per-upload checkbox explicitly authorizes sending supported package names only to official registries. It does not send source code, paths, credentials, or installed versions. Registry "latest" versions are descriptive metadata and are never treated as installed versions. An optional AI explanation requires a separate explicit confirmation and sends a bounded summary of finding metadata and unresolved dependency names/constraints, never source contents or file paths. AI text is not a verified assessment result. A no-known-match or no-pattern-match result is **not** a guarantee that software is secure. SentinelForge does not update dependencies or generate patches.

The parser coverage is deliberately partial for formats with executable or highly dynamic build definitions (for example Gradle scripts, setup/Conan recipes, and Swift package code). Unsupported or unresolved data is labeled rather than inferred. Advisory matching is only performed for ecosystems configured in `backend/app/engine.py`.

## Data retention

Uploaded file contents are processed in memory for the assessment and are not written as project files. A bounded in-memory cache (up to eight recent assessments, expiring after 30 minutes) temporarily holds detailed live results, source-import references, package inventory and unresolved declarations so users can inspect the live report and retry unavailable advisory lookups; these details are not persisted. Persistent case records contain assessment status, stage statuses, aggregate discovery counts, package/version details only for advisory matches, and source/configuration finding metadata (rule, severity, recommendation, relative file path, and line number). Source snippets and file contents, clean package names/versions, dependency-file paths and unresolved declaration contents are not retained. Existing job results are redacted during database initialization. Candidate inventory comparison and patch-export endpoints return `410 Gone` because they require retaining clean project inventories.

## Optional PostgreSQL / pgvector

Set a strong `POSTGRES_PASSWORD` in a root `.env` (see `.env.example`), then run `docker compose up -d db`. In the backend shell, set `DATABASE_URL` to the PostgreSQL connection URL with that password (URL-encode special characters) before starting uvicorn. Optional `NVD_API_KEY` is read from the backend environment. The dashboard fetches individual public CVE/GHSA records and stores them in pgvector when configured; no continuous advisory crawling is provided. The Docker Compose service is for the database, not arbitrary source-code execution.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

Test transport fixtures are confined to unit tests; runtime uses actual HTTP endpoints. Tests cover input parsing, failure states, persistence, permissions, and WebSocket delivery. Network-dependent integration and frontend production builds should be checked on the deployment machine.

## Operational boundaries

Designed for a single local operator; run one backend worker on loopback, not a public server. SQLite stores case summaries and vulnerability findings, hashes review tokens, and retains account audit events. The workspace key is manually entered and not persisted by the dashboard. Use application-specific authentication, TLS, retention controls, dependency review, and operational testing before any wider deployment. The service does not run exploits, scan third-party targets, execute submitted code, automatically rewrite application source, perform Docker regression tests, implement LangGraph remediation loops, or open pull requests. No scientific benchmark results are asserted.

Sources: https://google.github.io/osv.dev/post-v1-query/ ; https://docs.github.com/en/rest/security-advisories/global-advisories ; https://nvd.nist.gov/developers/vulnerabilities
