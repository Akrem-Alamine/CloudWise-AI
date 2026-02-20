# CloudWise AI

CloudWise AI is a multi-agent AI platform for automated code analysis and cloud configuration review. Point it at any public GitHub repository and a team of specialized agents — security analyst, best-practices auditor, cloud-config advisor, critic, and report generator — collaborates through a LangGraph orchestrator to deliver a structured report with security findings, best-practice scores, and actionable recommendations. Results are persisted in PostgreSQL, embeddings stored in ChromaDB for RAG-enhanced follow-up queries, and the whole workflow is secured with zero-trust middleware, RS256 JWT authentication, and Stripe-gated subscription tiers.

---

## Prerequisites

- Python ≥ 3.11
- Node.js ≥ 20
- Docker Engine ≥ 24 and Docker Compose v2
- A [Groq API key](https://console.groq.com)

---

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/Akrem-Alamine/CloudWise-AI.git
cd CloudWise-AI
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and set at minimum:

```env
GROQ_API_KEY=gsk_...          # required — Groq LLM access
SECRET_KEY=<random-string>    # required — app secret (any long random value)
ENCRYPTION_KEY=<32-byte-b64>  # required — field encryption key
```

All other variables have working defaults for a local setup. See the [Environment Variables](#environment-variables) table below for the full list.

### 3. Start backing services (PostgreSQL, Redis, ChromaDB)

```bash
docker compose up -d
```

This starts only the infrastructure services. The backend and frontend run locally in the next steps.

### 4. Install Python dependencies

```bash
pip install -e ".[dev]"
```

> Use a virtual environment: `python -m venv .venv && source .venv/bin/activate` before running the above.

### 5. Generate JWT keys

```bash
make keygen
```

This creates `keys/jwt_private.pem` and `keys/jwt_public.pem` used for RS256 token signing.

### 6. Run database migrations

```bash
make migrate
```

### 7. Start the backend

```bash
make run
```

The FastAPI server starts at `http://localhost:8000`. API docs are available at `http://localhost:8000/docs`.

### 8. Start the frontend

In a new terminal:

```bash
cd frontend
npm install
npm run dev
```

The Next.js dev server starts at `http://localhost:3000`.

### 9. Open the app

Visit `http://localhost:3000`, register an account, log in, and submit a public GitHub repository URL. The agent pipeline runs and returns a scored analysis report.

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | **yes** | — | Groq cloud API key |
| `SECRET_KEY` | **yes** | — | App secret (any long random string) |
| `ENCRYPTION_KEY` | **yes** | — | 32-byte base64 field-encryption key |
| `DATABASE_URL` | no | `postgresql+asyncpg://cloudwise:cloudwise@localhost:5432/cloudwise` | PostgreSQL DSN |
| `REDIS_URL` | no | `redis://localhost:6379/0` | Redis URL |
| `CHROMA_HOST` | no | `localhost` | ChromaDB host |
| `CHROMA_PORT` | no | `8000` | ChromaDB port |
| `JWT_PRIVATE_KEY_PATH` | no | `./keys/jwt_private.pem` | Path to RS256 private key |
| `JWT_PUBLIC_KEY_PATH` | no | `./keys/jwt_public.pem` | Path to RS256 public key |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | no | `30` | JWT access token TTL (minutes) |
| `GROQ_MODEL` | no | `qwen/qwen3-32b` | Groq model ID |
| `STRIPE_SECRET_KEY` | no | — | Stripe secret key (payments optional) |
| `STRIPE_WEBHOOK_SECRET` | no | — | Stripe webhook secret |
| `APP_ENV` | no | `development` | `development` or `production` |
| `LOG_LEVEL` | no | `INFO` | Logging verbosity |
| `RATE_LIMIT_PER_MINUTE` | no | `60` | Per-IP request rate limit |

---

## Useful Commands

| Command | Description |
|---|---|
| `make run` | Start the backend (uvicorn, with reload) |
| `make test` | Run the full test suite with coverage |
| `make lint` | Run ruff + mypy |
| `make format` | Auto-format code with ruff |
| `make migrate` | Apply database migrations |
| `make migrate-create msg="..."` | Create a new Alembic migration |
| `make keygen` | Regenerate JWT RS256 key pair |
| `docker compose up -d` | Start all infrastructure services |
| `docker compose down` | Stop all infrastructure services |

---

## Architecture

```
Browser (Next.js :3000)
    │
    │  /api/*  (rewrites → backend)
    ▼
FastAPI Backend (:8000)
    │
    ├── Auth middleware (RS256 JWT)
    ├── Rate-limiter middleware
    ├── Prompt-guard middleware (zero-trust)
    │
    └── POST /api/v1/analysis
            │
            ▼
     LangGraph Orchestrator (supervisor)
            │
     ┌──────┼──────────────────┐
     │      │                  │
     ▼      ▼                  ▼
Security  Best-Practices   Cloud-Config
Analyst   Auditor          Advisor
     │      │                  │
     └──────┴────────┬─────────┘
                     │
                     ▼
                  Critic
                     │
                     ▼
            Report Generator
                     │
                     ▼
          PostgreSQL (results)
          ChromaDB   (RAG embeddings)
          Redis      (cache / rate-limit)
```
