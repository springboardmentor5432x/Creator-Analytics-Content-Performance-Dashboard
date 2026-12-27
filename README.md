<h1 align="center">CreatorIQ</h1>

<p align="center">
  <strong>Empowering Creators Through Data Ownership, Transparency &amp; Intelligent Insights</strong>
</p>

<p align="center">
  <strong>A Unified Creator Analytics &amp; Content Performance Platform</strong><br/>
  Turning fragmented social media data into meaningful insights, smarter decisions, and creator-controlled collaboration.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12"/>
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React 18"/>
  <img src="https://img.shields.io/badge/Vite-6-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite 6"/>
  <img src="https://img.shields.io/badge/SQLAlchemy-ORM-D71F00?style=for-the-badge" alt="SQLAlchemy"/>
</p>

<p align="center">
  <a href="#the-problem">The Problem</a> &bull;
  <a href="#our-solution">Our Solution</a> &bull;
  <a href="#key-capabilities">Features</a> &bull;
  <a href="#system-architecture">Architecture</a> &bull;
  <a href="#getting-started">Get Started</a>
</p>

---

## Overview

The creator economy has opened new opportunities for individuals to build audiences, create digital content, collaborate with brands, and generate income. However, creators often face a fragmented digital environment: performance data is distributed across multiple platforms, understanding audience behaviour requires switching between dashboards, revenue records can be scattered across sources, and sharing metrics with agencies and marketing teams creates privacy and ownership concerns.

**CreatorIQ** addresses these challenges through a unified, privacy-conscious analytics platform. It brings social media performance, audience insights, content intelligence, growth trends, revenue tracking, reporting, and consent-based collaboration into one workspace — putting creators in control of their own data.

---

## The Problem

### A Growing Digital Economy, Fragmented Creator Intelligence

- **01. Fragmented Performance Data:** Creators working across multiple social platforms must navigate different analytics interfaces, reporting formats, and metric definitions, making cross-platform comparison difficult.
- **02. Limited Access to Meaningful Insights:** Raw views, likes, comments, and follower counts do not automatically explain what works. Creators need historical trends, engagement comparisons, audience insights, and data-grounded recommendations.
- **03. Information and Power Imbalance:** Independent creators often have less access to analytical tooling than established agencies and brands, making it harder to demonstrate value during collaborations.
- **04. Data Ownership and Privacy Concerns:** Sharing account credentials or unrestricted analytics access introduces security and privacy risks. Creators need granular control over what is shared, with whom, and when access expires.
- **05. Revenue Visibility Challenges:** Creator income can span multiple sources and currencies. Separating financial tracking from content analytics reduces financial clarity.

**Why this matters:** Reducing these gaps makes creator analytics more accessible, transparent, and creator-controlled.

---

## Our Solution

CreatorIQ centralizes connected social accounts, content evaluation, growth trends, creator-owned revenue records, professional PDF/Excel/CSV reporting, and granular collaboration controls into a single role-based web application.

| Problem | CreatorIQ Approach |
| --- | --- |
| Fragmented analytics | Unified multi-platform dashboard |
| Difficult performance evaluation | Side-by-side content comparison and engagement analytics |
| Limited growth visibility | Historical trends and deterministic reach forecasting |
| Unclear content strategy | Hashtag analysis and data-backed recommendations |
| Uncontrolled data sharing | Consent-based, granular permissions enforced on the backend |
| Scattered revenue records | Creator-owned, currency-separated revenue tracking |
| Manual reporting | Multi-page A4 PDF, Excel (`.xlsx`), and CSV exports |

> **Core Principle:** Creators own their data, understand their performance, and control who accesses their workspace.

---

## Key Capabilities

### 1. Unified Social Media Analytics
Connect supported social accounts and inspect provider-reported metrics in one dashboard:
- **Supported Platforms:** YouTube, Instagram, Facebook Pages, LinkedIn, and X
- Cross-platform content views, likes, comments, shares, saves, and engagement rate analysis
- Platform-wise performance comparisons, audience insights, and historical growth monitoring
- Explicit metric availability indicators (unavailable metrics appear as `N/A` or `null`, never fabricated values)

### 2. Content Intelligence
- Sortable and searchable content analytics across connected platforms
- Side-by-side comparison of up to four posts (views, likes, comments, shares)
- Engagement-rate comparison and published/scheduled status tracking (`ContentManagerPage`)
- *Note: Publishing and rescheduling remain on the native social platforms.*

### 3. Audience & Growth Insights
- Audience demographics, geography, device usage, and active-hour visualizations where supported
- 7-day, 30-day, and 90-day trend windows with daily and weekly aggregations
- Historical follower/subscriber growth, hashtag performance, and hashtag co-occurrence pairs
- Deterministic linear reach forecasting with an 80% confidence band when sufficient historical observations exist

### 4. Intelligent Recommendation Engine
- Best posting-hour suggestions grounded in recorded engagement history
- Top-performing hashtags and topic suggestions
- Growth strategy observations, follower trend analysis, publishing consistency, and audience insight coverage indicators

### 5. Creator Revenue Management
- Creator-owned revenue records by income source with inline editing
- Revenue trends and source-wise breakdowns
- Strict currency separation (multiple currencies are reported per currency rather than summed improperly)

### 6. Professional Reporting
- **Supported Formats:** Multi-page A4 PDF (generated locally via ReportLab with CreatorIQ branding, executive KPI summary, vector charts, period comparison table, and insights), Excel (`.xlsx`), and formula-injection-safe CSV
- Live report preview with platform scope, preset windows (`7/30/90` days), custom date ranges, print support, and download history
- Weekly and monthly saved report schedules with in-process execution and manual triggers

### 7. Consent-Based Collaboration
- Collaborators request workspace access; Creators approve, decline, customize, or revoke permissions per category (`profile`, `followers`, `content`, `audience`, `growth`, `revenue`, `platforms`)
- Updates take effect immediately on the next request and are enforced server-side on every endpoint

### 8. Multi-Role Workspaces
CreatorIQ separates experience, navigation, and subtle role identity across four distinct roles:

| Role | Key Capabilities & Modules | Privacy Boundary |
| --- | --- | --- |
| **Creator** | Overview, Creator Discovery, Connected Accounts, Content Manager, Content Analytics, Audience Insights, Growth & Trends, Recommendations, Revenue, Reports, Notifications, Shared Access, Account Settings | Owns all private OAuth tokens, social data, and collaborator approvals |
| **Agency** | Agency Overview, Creator Access, Campaigns, Content, Reports, Notifications, Team Management (Owner, Admin, Campaign Manager, Analyst, Viewer), Account Settings | Views only creator-approved summaries; campaigns never bypass consent |
| **Marketing Team** | Marketing Overview, Creator Access, Notifications, Account Settings | Views only creator-approved summaries; never sees private credentials |
| **Administrator** | Enterprise Admin Control Center (Overview, User Management, Roles & Permissions, Social Accounts, Integration Management, Sync Monitoring, System Health, Error Logs, Audit Logs, Notifications, Security Settings, Platform Configuration, Access Governance), Account Settings | Manages users, health, and governance without accessing private creator credentials or raw creator analytics |

### 9. Security & Privacy
- JWT authentication (`HS256`) and Argon2 password hashing (`pwdlib`)
- Fernet symmetric encryption at rest for OAuth access and refresh tokens
- Backend-enforced RBAC (`require_roles`, `require_permissions`) and consent gating
- Login brute-force rate limiting, session-version rotation on password change, other-session revocation, and login activity logs
- CSV formula-injection neutralization and OAuth callback query redaction in Uvicorn access logs

---

## How CreatorIQ Works

```mermaid
flowchart TD
    A["Social Media Platforms"] --> B["OAuth Authentication"]
    B --> C["Encrypted Token Storage (Fernet)"]
    C --> D["Data Synchronization"]
    D --> E["FastAPI Backend"]
    E --> F["SQLAlchemy Data Layer"]
    F --> G["Analytics & Intelligence"]
    G --> H["Creator Dashboard"]
    H --> I["Recommendations & PDF Reports"]
    H --> J["Consent-Based Collaboration"]
    J --> K["Agency / Marketing Workspace"]
```

1. A creator registers and initializes a personal workspace.
2. Supported social accounts are authorized through official OAuth flows.
3. Tokens are encrypted at rest and used to synchronize available provider metrics.
4. Analytics, forecasting, recommendation, and reporting services compute metrics strictly from stored observations.
5. Creators optionally approve scoped access for Agency or Marketing Team collaborators.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Frontend["Frontend Layer"]
        A["React 18"]
        B["Vite 6"]
        C["Recharts & Lucide React"]
    end

    subgraph Backend["Backend Layer"]
        D["FastAPI REST API"]
        E["JWT & Argon2 Auth"]
        F["RBAC & Consent Guards"]
        G["Analytics & OAuth Services"]
        H["ReportLab PDF / XLSX / CSV"]
    end

    subgraph Data["Data Layer"]
        I["SQLAlchemy ORM"]
        J[("SQLite / PostgreSQL")]
        K["Alembic Migrations"]
    end

    subgraph External["External Services"]
        L["YouTube Data & Analytics APIs"]
        M["Meta Graph API (Instagram & Facebook)"]
        N["LinkedIn Community & Profile APIs"]
        O["X API v2"]
    end

    A --> B
    B --> D
    C --> A
    D --> E
    D --> F
    D --> G
    D --> H
    G --> I
    H --> I
    I --> J
    K --> J
    G <--> External
```

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, Vite 6 |
| **UI & Visualization** | Lucide React, Recharts |
| **Backend API** | Python 3.12, FastAPI, Uvicorn |
| **Data Validation** | Pydantic v2, pydantic-settings |
| **ORM & Migrations** | SQLAlchemy 2, Alembic |
| **Database** | SQLite (local development), PostgreSQL (Docker / production) |
| **Authentication & Security** | python-jose (JWT), pwdlib (Argon2), cryptography (Fernet) |
| **Reporting** | ReportLab (PDF), Python stdlib (`zipfile` XLSX, `csv`) |
| **Testing & CI** | pytest, FastAPI TestClient, Vitest, React Testing Library, GitHub Actions |
| **Containers** | Docker, Docker Compose |

---

## Project Structure

```text
Creator_IQ/
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── app/
│   │   ├── routers/
│   │   ├── services/
│   │   ├── scripts/
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── database.py
│   │   ├── security.py
│   │   ├── token_security.py
│   │   ├── report_exports.py
│   │   ├── config.py
│   │   └── main.py
│   ├── migrations/
│   ├── tests/
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── .env.example
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── src/
│   │   ├── __tests__/
│   │   ├── pages/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   ├── analyticsMode.jsx
│   │   ├── chartTheme.jsx
│   │   └── styles.css
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └── vite.config.js
├── docs/
├── schema/
├── .env.example
├── .gitignore
├── CHANGELOG.md
├── docker-compose.yml
├── run_tests.bat
├── start_project.bat
└── README.md
```

---

## Getting Started

### Prerequisites
- **Python 3.12**
- **Node.js 20+** (GitHub Actions CI uses Node 22) and **npm**
- **Git**
- Optional: **Docker Desktop** with Docker Compose for containerized setup

### 1. Clone the Repository
```powershell
git clone https://github.com/KamaleshTech/Creator_IQ.git
cd Creator_IQ
```

### 2. Backend Setup
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Generate a Fernet encryption key and add it to `backend/.env`:
```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Minimum local values in `backend/.env`:
```env
JWT_SECRET_KEY=replace-with-a-long-random-secret
OAUTH_TOKEN_ENCRYPTION_KEY=your-generated-fernet-key
SEED_DEMO_DATA=true
```

Start the FastAPI server (Alembic migrations and optional demo seeding run on startup):
```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```
- **Backend API:** `http://127.0.0.1:8001`
- **Swagger / OpenAPI Docs:** `http://127.0.0.1:8001/docs`

### 3. Frontend Setup
In a second terminal:
```powershell
cd frontend
npm install
npm run dev
```
- **Frontend App:** `http://localhost:5173` (Vite proxies `/api` requests to `http://127.0.0.1:8001`)

### 4. Local Demo Accounts
When `SEED_DEMO_DATA=true` is enabled for local development:

| Role | Email | Password |
| --- | --- | --- |
| **Creator** | `demo@creatoriq.dev` | `CreatorIQ@123` |
| **Agency** | `agency@creatoriq.dev` | `AgencyDemo@123` |
| **Marketing Team** | `marketing@creatoriq.dev` | `MarketingDemo@123` |
| **Administrator** | `admin@creatoriq.dev` | `CreatorIQAdmin@123` |

> **Security Notice:** These credentials are for local development and evaluation only. Disable `SEED_DEMO_DATA` (`false`) and replace all secrets before any public or production deployment.

---

## Docker Setup

From the project root:
```powershell
Copy-Item .env.example .env
# Set a strong JWT_SECRET_KEY and OAUTH_TOKEN_ENCRYPTION_KEY in .env
docker compose up --build
```

| Service | URL |
| --- | --- |
| **Frontend** | `http://localhost:4173` |
| **Backend API** | `http://localhost:8000` |
| **API Docs** | `http://localhost:8000/docs` |
| **PostgreSQL** | Internal Docker service |

Stop containers:
```powershell
docker compose down
```
Remove database volume as well *(destructive)*:
```powershell
docker compose down -v
```

---

## Configuration & Integrations

Live social connections require external developer applications, approved scopes, and registered callback URLs:

| Platform | Integration Mechanism |
| --- | --- |
| **YouTube** | Google OAuth 2.0, YouTube Data API v3, and YouTube Analytics API |
| **Instagram** | Instagram API with Unified Login / Meta Graph API |
| **Facebook Pages** | Meta Graph API (`pages_show_list`, `pages_read_engagement`) |
| **X (Twitter)** | OAuth 2.0 with PKCE & X API v2 |
| **LinkedIn** | LinkedIn OAuth (Login/Posting App 1 + Community Management App 2 separated) |

See [backend/.env.example](backend/.env.example) for the full environment variable reference.

> **Provider Availability Note:** Connector implementation does not guarantee access to all platform metrics in every developer account. Live retrieval depends on Meta/LinkedIn/Google/X app review approvals, account eligibility, granted scopes, and API access tiers.

---

## Testing & Quality Assurance

### Backend Tests (`208` tests)
From `backend`:
```powershell
python -m pytest -q
```

### Frontend Tests (`14` tests) & Production Build
From `frontend`:
```powershell
npm test -- --run
npm run build
```

### Continuous Integration
GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) automatically verifies backend `pytest`, frontend `Vitest` tests, and the Vite production bundle on pushes and pull requests.

---

## Scope, Limitations & Future Direction

### Current Scope & Honest Boundaries
- Live provider analytics depend on external API approvals, scopes, account type, and tier limits.
- Social account syncing is triggered via connect/manual sync flows (plus hourly in-process scheduled report runner) rather than a distributed background job queue.
- Content publishing and rescheduling remain on the native social platforms.
- Production hosting requires external secret management, HTTPS/reverse proxy TLS termination, monitoring, and backups.

### Intended Outcomes & Future Enhancements
CreatorIQ aims to give independent creators fair access to transparent analytics and creator-controlled sharing. Future directions include background data-ingestion workers, expanded campaign attribution workflows, deeper localization, and enterprise observability integrations.

---

## Documentation

- [Architecture & Workflows](docs/architecture-and-workflows.md)
- [Milestone 2 Architecture](docs/milestone2-architecture.md)
- [Milestone 2 Setup Guide](docs/MILESTONE2_SETUP.md)
- [Milestone 2 End-to-End Guide](docs/MILESTONE2_END_TO_END_GUIDE.md)
- [Milestone 3 Guide](docs/MILESTONE3_GUIDE.md)
- [Platform Connection Guide](docs/PLATFORM_CONNECTION_GUIDE.md)
- [Validation Notes](docs/VALIDATION_NOTES.md)
- [Changelog](CHANGELOG.md)

---

## Contributing

1. Fork the repository and create a feature branch.
2. Implement your changes and ensure `pytest` and `npm test -- --run && npm run build` pass.
3. Preserve existing privacy boundaries, RBAC checks, and token security rules.
4. Open a pull request describing your changes clearly.

---

<p align="center">
  <strong>CreatorIQ</strong><br/>
  <em>Better Insights. Fairer Collaboration. Creator-Owned Data.</em>
</p>
