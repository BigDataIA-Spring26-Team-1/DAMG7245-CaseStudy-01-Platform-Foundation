# PE OrgAIR Platform Foundation

FastAPI service for company and assessment management backed by Snowflake, with Redis caching and S3 connectivity checks.

## Tech Stack
- FastAPI (Python 3.12)
- Pydantic v2
- Snowflake (primary database)
- Redis (cache)
- AWS S3 (connection health check)
- Docker + docker-compose

## Project Layout
```
pe-org-air-platform/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── models/
│   ├── routers/
│   ├── services/
│   └── database/
├── tests/
├── docker/
├── requirements.txt
└── .env
```

## Prerequisites
- Python 3.12
- Poetry (recommended for dependency management)
- Docker (optional, for containerized run)
- Snowflake account/warehouse access

## Install Dependencies (Poetry)
From `pe-org-air-platform/`:
```bash
poetry install
```

Optionally activate the virtual environment:
```bash
poetry shell
```

If you prefer running without a shell, use:
```bash
poetry run <command>
```

Note: If your environment does not have `pyproject.toml`, add it before using Poetry,
or install dependencies via `pip` and `requirements.txt`.

## Environment Configuration
Create `.env` inside `pe-org-air-platform/` using the template at the repo root:

Windows (PowerShell):
```powershell
Copy-Item ..\.env.example .\.env
```

macOS/Linux:
```bash
cp ../.env.example ./.env
```

Required values for local usage:
- Snowflake: `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD`
- Redis: `REDIS_URL` (or `REDIS_HOST`/`REDIS_PORT`/`REDIS_DB`)
- S3 is optional for local dev (health check will report `not_configured` if empty)

## Database Schema
Apply the Snowflake DDL in:
```
app/database/schema.sql
```
Use your preferred Snowflake client or UI to execute the script.

## Running the API (Local)
```bash
poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Running with Docker
From `pe-org-air-platform/`:
```bash
docker compose -f docker/docker-compose.yml up --build
```

From repo root:
```bash
docker compose -f pe-org-air-platform/docker/docker-compose.yml up --build
```

## Running Tests
```bash
poetry run pytest
```

## Swagger / OpenAPI
- http://localhost:8000/docs
- http://localhost:8000/redoc

## Caching Summary (Redis)
- Company by ID: 5 minutes
- Industry list: 1 hour
- Assessment by ID: 2 minutes
- Dimension weights: 24 hours

## Design Decisions
- Snowflake is the source of truth; Redis caches read-heavy data.
- Pydantic v2 models enforce enum values and field bounds.
- Soft delete on companies to preserve history.

## Known Limitations
- S3 integration is a connectivity check only (no uploads in this template).
- Schema is applied manually (no migrations included).

## Screenshots (Required for Submission)
Include screenshots for:
- `/health` response
- Swagger UI (`/docs`)
- Successful `pytest` run
