# BioPulse

### Creator profiles and campaign-aware links, with time-based routing and click analytics.

**Live deployment:** [https://biopulse.fastapicloud.dev](https://biopulse.fastapicloud.dev)  

**Live public bio example:** [https://biopulse.fastapicloud.dev/@Palak](https://biopulse.fastapicloud.dev/@Palak)

**API docs (Swagger):** [https://biopulse.fastapicloud.dev/docs](https://biopulse.fastapicloud.dev/docs)

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![SQLAlchemy 2](https://img.shields.io/badge/SQLAlchemy-2.x-D71F00?logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![PyJWT](https://img.shields.io/badge/Auth-PyJWT-333333)](https://pyjwt.readthedocs.io/)
[![Pytest](https://img.shields.io/badge/Tests-pytest-0A9EDC?logo=pytest&logoColor=white)](https://pytest.org/)
[![Docker](https://img.shields.io/badge/Containers-Docker-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

## Overview

BioPulse gives creators one place to publish a public bio page, manage short links, schedule campaign destinations, and review click activity. It combines a lightweight browser UI with a FastAPI API and relational click-event history.

### Core capabilities

- **Creator Studio (`/dashboard`):** Register or sign in, create and edit links, enable or disable them, set optional start and expiry times, rotate a slug, and view link and source-tag analytics.
- **Public bio (`/@<handle>`):** Displays a creator's bio and only links that are active within their configured time window.
- **Redirect and attribution (`/r/<slug>`):** Resolves live links at request time, records click events with a source tag, and returns a temporary redirect.
- **Campaign reporting:** Summarizes clicks by link, clicks in the past 24 hours, and source tag.
- **Link rotation:** The internal link row and its click history survive a slug change. The previous public slug is invalidated and returns `404`; BioPulse currently does not retain aliases or provide uninterrupted old-link routing.

> **Attribution and privacy:** BioPulse stores a SHA-256 fingerprint derived from request IP and User-Agent instead of storing the raw IP. The fingerprint is unsalted and stable, so it should not be described as anonymous or as strong privacy protection.

## Architecture & request flows

### Application architecture

```mermaid
flowchart TB
    Browser["Browser"]
    Studio["Creator Studio UI<br/>/dashboard"]
    PublicBio["Public Bio UI<br/>/@{handle}"]
    API["FastAPI application"]

    subgraph Routers["HTTP routes"]
        Auth["/auth"]
        Users["/users"]
        Links["/users/{handle}/links<br/>/links/{link_id}<br/>/public/{handle}"]
        Redirect["/r/{slug}"]
        Analytics["/users/{handle}/analytics"]
    end

    subgraph AuthServices["Authentication"]
        Bcrypt["bcrypt password hashing"]
        JWT["PyJWT bearer tokens"]
    end

    subgraph LinkServices["Link and click services"]
        Evaluator["UTC link lifecycle evaluator"]
        Hasher["SHA-256 IP + User-Agent fingerprint"]
        Dedupe["5-second per-link deduplication"]
    end

    ORM["SQLAlchemy ORM"]
    DB[("PostgreSQL 16<br/>users · links · click_events")]

    Browser --> Studio
    Browser --> PublicBio
    Studio --> API
    PublicBio --> API
    API --> Auth
    API --> Users
    API --> Links
    API --> Redirect
    API --> Analytics

    Auth --> Bcrypt
    Auth --> JWT
    Links --> JWT
    Links --> Evaluator
    Redirect --> Evaluator
    Redirect --> Hasher --> Dedupe

    Auth --> ORM
    Users --> ORM
    Links --> ORM
    Redirect --> ORM
    Analytics --> ORM
    ORM --> DB
```
---
### Redirect and click-deduplication lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor Visitor
    participant API as "FastAPI: GET /r/{slug}"
    participant Service as "Link & Click Services"
    participant DB as "PostgreSQL"

    Visitor->>API: Request short link
    API->>DB: Look up link by slug

    alt Slug does not exist
        DB-->>API: No matching row
        API-->>Visitor: 404 Not Found
    else Link exists
        DB-->>API: Link row
        API->>Service: Evaluate active flag and UTC start/expiry

        alt Link is disabled, scheduled, or expired
            Service-->>API: Link is not active
            API-->>Visitor: 410 Gone
        else Link is active
            Service->>Service: SHA-256(IP + User-Agent)
            Service->>DB: Check same link + fingerprint (5s window)

            alt No recent duplicate
                DB-->>Service: No matching click
                Service->>DB: Insert ClickEvent and commit
            else Duplicate
                DB-->>Service: Matching click found (skip insert)
            end

            Service-->>API: Destination URL
            API-->>Visitor: 302 / 307 Redirect
        end
    end
```

## Data model

SQLAlchemy defines three application tables:

| Table | Columns of note | Keys, indexes, and relationships |
|---|---|---|
| `users` | `id`, `email`, `handle`, `bio`, `password_hash`, `created_at` | Integer primary key. `handle` and `email` are unique and indexed (`email` is nullable). A user owns many links. |
| `links` | `id`, `user_id`, `slug`, `title`, `target_url`, `source_tag`, `starts_at`, `expires_at`, `is_active`, `created_at` | Integer primary key. `user_id` is an indexed FK to `users.id`; `slug` is unique and indexed. A link has many click events. |
| `click_events` | `id`, `link_id`, `source_tag`, `visitor_hash`, `referrer`, `clicked_at` | Integer primary key. `link_id` is an FK to `links.id`. `visitor_hash` and `clicked_at` are indexed; `(link_id, clicked_at)` has a composite index. |

Both foreign keys specify `ON DELETE CASCADE`, and the SQLAlchemy relationships cascade deletion of links and their click history. Timestamp columns use `DateTime(timezone=True)`, which maps to PostgreSQL `TIMESTAMP WITH TIME ZONE` (`TIMESTAMPTZ`). Application-generated timestamps are aware UTC values, giving schedule comparisons and analytics a consistent point in time. Supply timezone-aware ISO-8601 values for scheduled link boundaries.

## Engineering decisions & trade-offs

| Choice | Rationale | Trade-off / limitation |
|---|---|---|
| **Evaluate schedules at request time** | A common UTC lifecycle evaluator makes a link scheduled, active, disabled, or expired without a cron job or background worker updating state. | The status is computed on reads and redirects, rather than maintained asynchronously. |
| **Return `302 Found`** | A temporary redirect is appropriate for destinations creators can edit or disable; it avoids declaring a permanent mapping with `301`. | The redirect handler does not set explicit cache-control headers. A `302` by itself cannot guarantee every client or intermediary will always re-request the URL. |
| **SHA-256 fingerprint with a five-second window** | Suppresses repeat events for the same link and fingerprint within five seconds, which can reduce accidental rapid repeat-click counts. Raw IP is not saved in the click row. | This is best-effort deduplication, not bot detection. The unsalted fingerprint is linkable, and observed IP depends on proxy configuration. |
| **Stable `link.id`, separate public `slug`** | `ClickEvent` references the internal link ID, so slug regeneration keeps past clicks in the same analytics history. | The previous slug is not aliased and stops working after rotation; rotation is not zero-downtime for already shared URLs. |
| **Stateless JWT and ownership checks** | Signed bearer tokens identify the user without a server-side session. Protected routes return `401` for missing/invalid credentials and `403` for an authenticated user attempting to access another user's link or analytics. | The dashboard stores the bearer token in `localStorage`; tokens expire after the configured lifetime. |

## API reference

Protected endpoints require `Authorization: Bearer <token>`. Public bio, public profile lookup, and redirect endpoints do not require authentication.

| Method | Endpoint | Auth required | Description |
|---|---|---:|---|
| `GET` | `/` | No | Redirects to `/dashboard`. |
| `GET` | `/health` | No | Executes a database `SELECT 1` health check. |
| `GET` | `/dashboard` | No | Serves the Creator Studio HTML. |
| `GET` | `/@{handle}` | No | Serves the public bio page shell. |
| `GET` | `/static/{path}` | No | Serves frontend static assets. |
| `POST` | `/auth/register` | No | Creates an account with a bcrypt password hash and returns a JWT. |
| `POST` | `/auth/login` | No | Verifies credentials and returns a JWT. |
| `GET` | `/auth/me` | Yes | Returns the current user's ID, handle, and bio. |
| `POST` | `/users` | No | Legacy user creation endpoint accepting email, handle, and bio. The schema does not accept a password even though `password_hash` is required in the model; this endpoint is currently incomplete. |
| `GET` | `/users/{handle}` | No | Retrieves a user by handle. |
| `POST` | `/users/{handle}/links` | Yes | Creates a link for the authenticated owner's profile. |
| `GET` | `/users/{handle}/links` | Yes | Lists the authenticated user's links. |
| `PATCH` | `/links/{link_id}` | Yes | Updates an owned link, destination, source tag, or schedule. |
| `POST` | `/links/{link_id}/regenerate` | Yes | Rotates an owned link's slug while preserving the link row and click history. |
| `DELETE` | `/links/{link_id}` | Yes | Deletes an owned link and its click events. |
| `GET` | `/public/{handle}` | No | Returns public bio data and currently live links. |
| `GET` | `/r/{slug}` | No | Checks link status, deduplicates/persists click when applicable, then returns `302`; accepts optional `src` (max 50 characters). |
| `GET` | `/users/{handle}/analytics` | Yes | Returns link totals, active links, total and last-24-hour clicks, and source breakdown. |
| `GET` | `/docs` | No | FastAPI interactive API documentation. |
| `GET` | `/redoc` | No | FastAPI ReDoc documentation. |
| `GET` | `/openapi.json` | No | Generated OpenAPI schema. |

## Project structure

```text
biopulse/
├── app/
│   ├── __init__.py
│   ├── main.py                 # App initialization, pages, health check, router wiring
│   ├── config.py               # Environment-backed settings
│   ├── database.py             # SQLAlchemy engine and session dependency
│   ├── models.py               # User, Link, and ClickEvent models
│   ├── schemas.py              # Pydantic request/response schemas
│   ├── auth.py                 # bcrypt, JWT, current-user dependency
│   ├── services.py             # Link lifecycle and click attribution helpers
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── users.py
│   │   ├── links.py
│   │   ├── redirect.py
│   │   └── analytics.py
│   └── static/
│       ├── dashboard.html
│       ├── bio.html
│       └── styles.css
├── tests/
│   ├── __init__.py
│   └── test_biopulse.py        # Five FastAPI integration tests using SQLite
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## Getting started

### Docker Compose

Docker Compose builds the API image and starts PostgreSQL 16. The database health check gates startup of the API container. PostgreSQL is available to the web container at `db:5432`; its port is not published to the host.

In PowerShell:

```powershell
$env:POSTGRES_PASSWORD = "choose-a-local-db-password"
$env:SECRET_KEY = "replace-with-a-long-random-secret"
docker compose up --build
```

Or create a `.env` file at the repository root:

```dotenv
POSTGRES_PASSWORD=choose-a-local-db-password
SECRET_KEY=replace-with-a-long-random-secret
```

The Compose file has development fallbacks; replace them for any shared or deployed environment. The app is then available at [http://localhost:8000/dashboard](http://localhost:8000/dashboard).

### Environment variables

| Variable | Default / requirement | Description |
|---|---|---|
| `DATABASE_URL` | Required by app settings; provided by Compose for `web` | SQLAlchemy connection string for PostgreSQL. For local development, point it to your host database. |
| `SECRET_KEY` | `biopulse-dev-secret-change-me` (also Compose fallback) | Secret used to sign and verify JWTs. Set a long random value outside local development. |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Access token lifetime (24 hours). |
| `APP_ENV` | `development` | Environment setting; currently does not change application behavior. |
| `POSTGRES_PASSWORD` | `biopulse_password` in Compose | PostgreSQL password; Compose uses it for the database and to construct the web service's `DATABASE_URL`. |

Settings are loaded from environment variables or `.env` by Pydantic Settings; unrecognized keys are ignored. Compose passes `DATABASE_URL` and `SECRET_KEY` to the application, while the other application settings use their defaults unless configured separately.

### Local development

Install Python 3.12 and PostgreSQL 16, create a database named `biopulse`, and run from the project root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

$env:DATABASE_URL = "postgresql://postgres:your-local-password@localhost:5432/biopulse"
$env:SECRET_KEY = "replace-with-a-long-random-local-secret"
uvicorn app.main:app --reload
```

The app creates missing tables from SQLAlchemy metadata at import/startup. Useful local URLs:

- Creator Studio: [http://localhost:8000/dashboard](http://localhost:8000/dashboard)
- Public profile: `http://localhost:8000/@<handle>`
- Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health check: [http://localhost:8000/health](http://localhost:8000/health)

### Run the tests

```powershell
pytest -v
```

The five tests use FastAPI's `TestClient` and an in-memory SQLite database (not PostgreSQL). They cover:

1. Account registration, duplicate-handle rejection, successful login, and invalid-password rejection.
2. Ownership enforcement when another authenticated user attempts to edit or delete a link.
3. Public bio filtering of scheduled and expired links.
4. HTTP 302 redirect behavior and click deduplication/source attribution.
5. Slug regeneration, old-slug invalidation, and preservation of historical analytics under the new slug.
