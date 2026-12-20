<!-- SentinelForge X | GitHub README -->

<div align="center">

<img width="100%" alt="SentinelForge X — Defensive Security Intelligence" src="https://capsule-render.vercel.app/api?type=waving&color=0:050B18,45:102A43,100:00D9FF&height=235&section=header&text=SentinelForge%20X&fontSize=62&fontColor=E6Faff&fontAlignY=38&desc=DEFENSIVE%20SECURITY%20INTELLIGENCE&descSize=17&descAlignY=62&animation=fadeIn" />

# SENTINELFORGE X

**Intelligence Beyond Detection. Security Beyond Automation.**

<img alt="Discover dependencies. Correlate live advisories. Investigate with evidence." src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=17&duration=2500&pause=750&color=00C7F7&center=true&vCenter=true&width=720&height=48&lines=DISCOVER+%E2%86%92+CORRELATE+%E2%86%92+INVESTIGATE;LIVE+ADVISORIES.+REAL+EVIDENCE.;LOCAL-FIRST+DEFENSIVE+ANALYSIS." />

[![Python](https://img.shields.io/badge/PYTHON-3.11%20%7C%203.12-101C2C?style=for-the-badge&logo=python&logoColor=00D9FF)](backend/requirements.txt)
[![FastAPI](https://img.shields.io/badge/FASTAPI-API-101C2C?style=for-the-badge&logo=fastapi&logoColor=00D9FF)](backend/app/main.py)
[![Next.js](https://img.shields.io/badge/NEXT.JS-16-101C2C?style=for-the-badge&logo=nextdotjs&logoColor=white)](frontend/package.json)
[![React](https://img.shields.io/badge/REACT-19-101C2C?style=for-the-badge&logo=react&logoColor=00D9FF)](frontend/package.json)

![Local-first](https://img.shields.io/badge/LOCAL--FIRST-DEFENSIVE%20REVIEW-00A6BE?style=flat-square)
![Live events](https://img.shields.io/badge/LIVE-WEBSOCKET%20EVENTS-00A6BE?style=flat-square)
![Scope](https://img.shields.io/badge/SCOPE-AUTHORIZED%20PROJECTS%20ONLY-E8A849?style=flat-square)

[**Overview**](#overview) · [**Capabilities**](#capabilities) · [**Architecture**](#architecture) · [**Installation**](#quick-start) · [**Security & Privacy**](#security-and-privacy) · [**Tests**](#testing)

</div>

---

## Overview

**SentinelForge X** is a local, defensive dependency advisory review and source-assessment application. It brings package discovery, live vulnerability intelligence, heuristic security checks and case investigation into a single workspace.

Upload an authorized project, discover its dependency evidence, correlate resolved versions with public advisories, and investigate findings through a responsive, live dashboard.

> [!IMPORTANT]
> This is a bounded live implementation, not a production-ready autonomous vulnerability scanner or auto-patching platform. It reports evidence and uncertainty explicitly: no fabricated findings, synthetic security scores, benchmark claims or simulated attack events.

## Capabilities

| Module | What it does |
| :--- | :--- |
| 🧬 **Dependency discovery** | Recursively discovers manifests, lockfiles and supported SBOMs in files, folders and bounded ZIP archives. |
| 📡 **Live advisory matching** | Queries OSV for resolved packages and versions; identifies potential, confirmed, deferred and unavailable results. |
| 🔎 **Source intelligence** | Statically discovers imports, maps supported package identities and builds a technology fingerprint. |
| 🛡️ **Local security checks** | Flags selected risky source patterns and Docker/GitHub Actions configuration settings using heuristics. |
| 🌐 **Vulnerability explorer** | Searches NVD CVEs and retrieves individual CVE/GHSA records from NVD and GitHub. |
| ⚡ **Real-time dashboard** | Live WebSocket events, assessment stages, case history and actual backend RSS/CPU telemetry. |
| 🧠 **Optional AI explanation** | Administrator-configured OpenAI-compatible providers; sends a bounded finding summary only after explicit opt-in. |
| 🔐 **Account controls** | Bootstrap administrator, account creation, role-protected admin panel, encrypted AI credentials and audit events. |
| 🌍 **Passive website review** | Authorized passive checks, without exploit testing. |

## Architecture

The dashboard communicates with a local FastAPI service. Assessment stages run independently so malformed or missing manifests do not prevent source and configuration review.

```mermaid
flowchart TD
    U["USER · Authorized project"] --> F["Next.js 16 / React 19 dashboard"]
    F <-->|HTTP API · WebSocket events| A["FastAPI local backend"]
    A --> AUTH["Authentication and account controls"]
    A --> DISC["Recursive input discovery"]
    DISC --> MAN["Manifest / lockfile / SBOM parsing"]
    DISC --> IMP["Static import discovery"]
    DISC --> SRC["Local source and configuration checks"]
    MAN --> INV["Temporary dependency inventory"]
    IMP --> INV
    INV --> OSV["OSV · Exact-version advisory queries"]
    OSV --> R["Assessment results"]
    SRC --> R
    INV --> R
    R --> CACHE["Bounded in-memory live details"]
    R --> STORE["SQLite · Redacted case summaries"]
    R --> F
    A --> CVE["NVD / GitHub · Advisory lookup"]
    CVE -. Optional .-> PG["PostgreSQL / pgvector"]
    R -. Explicit opt-in .-> AI["AI provider · Bounded summary"]
    classDef core fill:#102a43,stroke:#00b8d9,color:#eaf8ff,stroke-width:2px
    classDef data fill:#143b37,stroke:#29b9a7,color:#e9fffa
    classDef ext fill:#392c19,stroke:#d9a441,color:#fff0cf
    class F,A,DISC,R core
    class STORE,CACHE,INV,PG data
    class OSV,CVE,AI ext
```

## Assessment workflow

<table>
<tr>
<td width="15%" align="center"><strong>01</strong><br>INGEST</td>
<td>Upload files, a project folder or a ZIP you are authorized to review. Preserve relative project paths and reject unsafe archive inputs.</td>
</tr>
<tr>
<td align="center"><strong>02</strong><br>DISCOVER</td>
<td>Detect manifests and lockfiles; inspect supported source imports and establish a temporary inventory with evidence.</td>
</tr>
<tr>
<td align="center"><strong>03</strong><br>CORRELATE</td>
<td>Match resolved identities and exact versions against OSV. Run independent source and configuration checks.</td>
</tr>
<tr>
<td align="center"><strong>04</strong><br>INVESTIGATE</td>
<td>Review stage statuses, findings, warnings, unresolved declarations and the live project inventory. Retry unavailable advisory lookups while details remain cached.</td>
</tr>
<tr>
<td align="center"><strong>05</strong><br>RETAIN</td>
<td>Save compact account-scoped case summaries and finding metadata, not uploaded source contents or clean project inventories.</td>
</tr>
</table>

## Dependency and source coverage

| Ecosystem | Discoverable artifacts |
| :--- | :--- |
| Python | `requirements*.txt`, `pyproject.toml`, `setup.cfg`, static `setup.py`, Pipfile/lock, Poetry, uv, pylock, environment YAML |
| JavaScript / TypeScript | `package.json`, npm lockfiles, Yarn, pnpm |
| Java / .NET | Maven POM, Gradle declarations/locks, `.csproj`, `.props`, NuGet locks/assets |
| PHP / Ruby / Rust | Composer, Gemfile, Cargo manifests and locks |
| Go / Dart / Swift / Elixir | Go modules, pubspec, Swift package/resolved files, Mix files |
| C / C++ / SBOM | Conan, vcpkg, supported CycloneDX and SPDX inputs |

<details>
<summary><strong>Expand parsing and advisory limitations</strong></summary>

- Python supports PEP 508 constraints, extras, markers, comments and relative requirements/constraints references. Lock versions take precedence in the same project directory.
- Static source imports are supported for Python, JavaScript/TypeScript, Java/Kotlin, C/C++, C#, PHP, Go, Rust, Ruby, Dart and Swift. Python uses AST parsing; others use bounded source-text parsing.
- Local/standard-library imports, ambiguous identities and unresolved mappings remain distinct. Import evidence does not establish runtime usage.
- Dynamic build definitions are only partially supported and are never executed.
- Conda entries are identified but not queried against PyPI records; pip entries are supported.
- Conan and vcpkg discovery does not imply a verified OSV ecosystem mapping.
- OSV matching occurs only for ecosystems configured in [engine.py](backend/app/engine.py).
- Ranges, missing versions, URL/VCS dependencies and malformed data stay unresolved. A registry's latest version is never assumed to be installed.

</details>

### Understand the result before acting

| Evidence | Meaning |
| :--- | :--- |
| **Confirmed version match** | Supported lock metadata supplies an exact package version that matches an advisory. |
| **Potential match** | An exact manifest declaration matches an advisory; installation is not established. |
| **Unresolved** | Package identity or installed version cannot be established from available evidence. |
| **Deferred / unavailable** | Not checked within the assessment limit or advisory service failed. |
| **No known match** | No match returned for the evidence checked; not a guarantee of security. |

Local heuristic source checks cover possible hard-coded credentials, dynamic execution, unsafe deserialization/YAML loading, shell execution with shell mode, risky HTML insertion and JavaScript URLs, disabled TLS verification and weak MD5/SHA-1 use across common source languages. These checks may produce false positives and are not a comprehensive code audit.

## Technology stack

<div align="center">

![Next.js](https://img.shields.io/badge/Next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-102A43?style=for-the-badge&logo=react&logoColor=61DAFB)
![Python](https://img.shields.io/badge/Python-102A43?style=for-the-badge&logo=python&logoColor=FFD43B)
![FastAPI](https://img.shields.io/badge/FastAPI-102A43?style=for-the-badge&logo=fastapi&logoColor=00C9A7)
![SQLite](https://img.shields.io/badge/SQLite-102A43?style=for-the-badge&logo=sqlite&logoColor=72C7FA)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-102A43?style=for-the-badge&logo=postgresql&logoColor=9BC7FF)
![Docker](https://img.shields.io/badge/Docker-102A43?style=for-the-badge&logo=docker&logoColor=56B8FF)

</div>

| Layer | Implementation |
| :--- | :--- |
| Dashboard | Next.js 16, React 19, responsive navigation, Ctrl/Cmd+K search and persisted themes |
| Backend | Python, FastAPI, Uvicorn, HTTPX and WebSocket events |
| Storage | SQLite; optional PostgreSQL with pgvector and psycopg |
| Account security | Argon2 password library and cryptography/Fernet |
| Advisory intelligence | OSV, NVD and GitHub Security Advisories |
| Runtime telemetry | psutil |
| Testing | pytest |

### Cinematic dashboard effects

The frontend includes **Motion, GSAP, Three.js, OGL, Anime.js, Lenis, PixiJS, Matter.js and Lottie** for page transitions, optional ambient effects, progress feedback and data-backed visualizations.

Heavy effects are loaded on demand and respect reduced-motion, touch, low-power and data-saving constraints where appropriate. CSS visualizations provide fallbacks. Rive is installed but deferred until a real animation asset is supplied via `NEXT_PUBLIC_RIVE_ASSET_URL` (for example, `/rive/brand.riv`).

See [frontend dependencies](frontend/package.json) and the [design system](frontend/DESIGN_SYSTEM.md).

## Quick start

### Prerequisites

- Git
- Python 3.11 or 3.12
- Node.js 22 recommended (compatible with Next.js 16)
- Two PowerShell terminals
- Docker only if using the optional PostgreSQL database

### 1. Clone the repository

```powershell
git clone https://github.com/divyabharathi2006/SentinelForge-Live.git
cd SentinelForge-Live
```

### 2. Launch the backend

In terminal 1:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

$env:SENTINEL_WORKSPACE_KEY = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")
$securePassword = Read-Host "Initial administrator password" -AsSecureString
$env:ADMIN_INITIAL_PASSWORD = [Net.NetworkCredential]::new("", $securePassword).Password
$env:AI_CREDENTIALS_KEY = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
$env:SENTINEL_ENV = "development"

.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> [!CAUTION]
> Generate a private `AI_CREDENTIALS_KEY` once and preserve the same value securely across backend restarts. Losing it prevents decryption of stored provider credentials. Never commit secrets or put them in frontend public assets.

### 3. Launch the dashboard

In terminal 2, from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

<div align="center">

[![Open local dashboard](https://img.shields.io/badge/OPEN-LOCAL%20DASHBOARD-00A6BE?style=for-the-badge&logo=googlechrome&logoColor=white)](http://127.0.0.1:3000)

</div>

Visit **http://127.0.0.1:3000** and sign in as `admindivya` with the password you just configured. Change the initial password when prompted. The workspace key is an API compatibility credential, not the dashboard login.

### Optional database setup

SQLite is used by default. To enable PostgreSQL/pgvector, set a strong `POSTGRES_PASSWORD` in a root `.env` using [the environment example](.env.example), then run from the repository root:

```powershell
docker compose up -d db
```

Set `DATABASE_URL` to the PostgreSQL connection URL in the backend shell before starting Uvicorn. URL-encode special characters in the password. Docker Compose runs the database service only; it does not run uploaded code. Individual advisory records can be stored in pgvector when configured; continuous crawling is not provided.

### Configuration

| Variable | Purpose |
| :--- | :--- |
| `SENTINEL_WORKSPACE_KEY` | API compatibility credential; use a strong private value |
| `ADMIN_INITIAL_PASSWORD` | Bootstrap administrator password |
| `AI_CREDENTIALS_KEY` | Persistent private Fernet key for provider credentials |
| `SENTINEL_ENV` | Backend environment (development for the local setup above) |
| `DATABASE_URL` | Optional PostgreSQL connection URL |
| `POSTGRES_PASSWORD` | Optional Compose database password |
| `NVD_API_KEY` | Optional NVD API key |
| `NEXT_PUBLIC_RIVE_ASSET_URL` | Optional public Rive animation asset URL |

AI providers are configured in the administrator panel: OpenAI, Gemini, Groq and local Ollama through supported OpenAI-compatible endpoints. Provider keys are encrypted and never returned by the API.

## Security and privacy

### Assessment limits

| Boundary | Limit |
| :--- | ---: |
| Upload size | 5 MiB |
| Individual supported file | 2 MiB |
| ZIP uncompressed content | 10 MiB |
| ZIP entries | 500 |
| Resolved dependencies checked against OSV | 500 per assessment |
| Live inventory displayed | Up to 2,000 rows |
| Cached assessment details | Up to 8 assessments / 30 minutes |
| Idle account session | 15 minutes |

Additional resolved packages beyond the OSV limit are **deferred**, not considered clean. Inventory summary counts include all analyzed evidence even when displayed rows are capped.

- Uploaded files are processed in memory, not extracted to disk or executed.
- ZIP traversal paths and symbolic links are rejected; nested archives are skipped.
- Generated directories such as `.git`, `node_modules`, `.venv`, `__pycache__`, `dist`, `build` and `target` are excluded.
- The 15-minute idle logout is enforced by both dashboard and backend; polling does not extend the session.

### Data boundaries

| Destination | Data sent or retained |
| :--- | :--- |
| OSV | Resolved package names and versions; no source contents |
| Official public registries | Supported package names only, with explicit per-upload opt-in; off by default |
| AI provider | Bounded finding metadata and unresolved names/constraints, only after separate explicit confirmation; no source contents or paths |
| Temporary in-memory cache | Live inventory, unresolved declarations, detailed results and source import references |
| Persistent storage | Account-scoped case status, stage status, aggregate counts, advisory-match package/version details, and finding metadata including rule, severity, recommendation, relative source path and line number |

Clean package names/versions, source snippets or file contents, dependency-file paths and unresolved declaration contents are not persisted. Existing job results are redacted during database initialization. Candidate inventory comparison and patch export endpoints return `410 Gone` because those features would require retaining clean inventories.

> [!WARNING]
> Run a single backend worker on loopback for local use. This is not designed for public deployment without additional authentication, TLS, retention controls, dependency review and operational testing. SentinelForge does not run exploits, execute submitted code, auto-patch dependencies, rewrite application source, run Docker regression tests, implement LangGraph remediation loops or open pull requests. AI explanations are not verified findings.

## Repository structure

```text
SentinelForge-Live/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI application
│   │   ├── auth.py                 # Authentication
│   │   ├── engine.py               # Assessment and advisory coordination
│   │   ├── dependency_parsers.py   # Manifest and lockfile parsing
│   │   ├── source_imports.py       # Static import discovery
│   │   ├── source_scan.py          # Local source checks
│   │   ├── package_metadata.py     # Optional registry metadata
│   │   ├── intel.py                # Public advisory intelligence
│   │   ├── ai_service.py           # Optional AI explanation
│   │   ├── website.py              # Passive website review
│   │   └── store.py                # Case persistence
│   ├── tests/                     # Backend test suite
│   ├── requirements.txt
│   └── schema.sql
├── frontend/
│   ├── app/                       # Dashboard UI
│   ├── DESIGN_SYSTEM.md
│   ├── package.json
│   ├── package-lock.json
│   └── next.config.mjs
├── .env.example
├── compose.yaml
└── README.md
```

## Testing

From the repository root, with the backend virtual environment installed:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

The backend test suite covers parsing, failure states, persistence, permissions and WebSocket delivery. Test transport fixtures are limited to unit tests; runtime uses real HTTP endpoints.

Check the frontend production build separately:

```powershell
cd frontend
npm run build
```

Network-dependent integration behavior and production builds should be validated on the deployment machine. No test pass count or benchmark is asserted here.

## Advisory sources and project links

- [OSV Query API](https://google.github.io/osv.dev/post-v1-query/)
- [NVD Vulnerability API](https://nvd.nist.gov/developers/vulnerabilities)
- [GitHub Global Security Advisories](https://docs.github.com/en/rest/security-advisories/global-advisories)
- [Report issues](https://github.com/divyabharathi2006/SentinelForge-Live/issues)
- [Contributors](https://github.com/divyabharathi2006/SentinelForge-Live/graphs/contributors)

<div align="center">

## Built for evidence. Designed for clarity.

**DISCOVER · CORRELATE · INVESTIGATE**

If this project helps you, consider leaving a star.

[![Stars](https://img.shields.io/github/stars/divyabharathi2006/SentinelForge-Live?style=for-the-badge&color=00A6BE)](https://github.com/divyabharathi2006/SentinelForge-Live/stargazers)
[![Forks](https://img.shields.io/github/forks/divyabharathi2006/SentinelForge-Live?style=for-the-badge&color=00A6BE)](https://github.com/divyabharathi2006/SentinelForge-Live/forks)

<img width="100%" alt="" src="https://capsule-render.vercel.app/api?type=waving&color=0:050B18,45:102A43,100:00D9FF&height=120&section=footer" />

</div>

<!-- Animated images depend on third-party README image services. All core documentation remains available as text. -->
