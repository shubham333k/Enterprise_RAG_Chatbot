# Enterprise RAG Chatbot

A self-hostable, multi-document Retrieval-Augmented Generation (RAG) platform with role-based access control (RBAC), multi-provider LLM support (OpenAI, Google Gemini, Groq), PII masking and source-attributed answers.

[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.36-FF4B4B.svg?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector_Store-orange.svg?style=for-the-badge)](https://www.trychroma.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://github.com/shubham333k/Enterprise_RAG_Chatbot/blob/main/LICENSE)

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Benchmarks](#benchmarks)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Quick Start](#quick-start)
- [Project Structure](#project-structure)
- [API Reference](#api-reference)
- [Security and Access Control](#security-and-access-control)
- [Deployment (Render)](#deployment-render)
- [Testing and Evaluation](#testing-and-evaluation)
- [Limitations](#limitations)
- [Contributing](#contributing)
- [License](#license)

## Overview

Enterprise RAG Chatbot lets employees query internal documents (policies, engineering docs, HR handbooks, sales material) while keeping each department's data isolated. It addresses three common gaps in "chat with your PDF" demos:

- **Department-level data isolation:** access filters are applied at the vector database query stage, before any retrieved chunk reaches the LLM.
- **No LLM vendor lock-in:** the generation layer is provider-agnostic (OpenAI, Gemini, Groq). The retrieval pipeline does not change when you switch providers.
- **CPU-only retrieval:** embeddings are generated locally with a small sentence-transformer model, so the only external network calls are to the LLM API.

## Key Features

- **Role-based access control and PII masking:** documents are partitioned by department (HR, Engineering, Sales, Public) and filtered by the user's role at query time. PII (such as emails and phone numbers) is masked by the guardrails pipeline.
- **Multi-provider LLM engine:** switch between OpenAI, Google Gemini and Groq with one environment variable (`LLM_PROVIDER`). Model names are configurable (`OPENAI_MODEL`, `GEMINI_MODEL`, `GROQ_MODEL`).
- **Source attribution:** every answer lists its source documents with filename, page, section and an excerpt.
- **Semantic retrieval:** local `all-MiniLM-L6-v2` embeddings stored in ChromaDB, with metadata filters for access control.
- **Guardrails:** access filtering, PII masking and heuristic hallucination checks live in `app/rag/guardrails/`.
- **Auth and API:** JWT authentication, bcrypt password hashing, per-minute rate limiting and interactive Swagger docs.

## Benchmarks

Measured on a local machine (CPU only) with the 4 sample documents in `data/sample_docs/` ingested under their respective access levels, using `scripts/enterprise_rag_eval.py`.

| Test | Result |
| --- | --- |
| Cross-role access test (10 queries where a role asks about another department's documents) | **0 restricted chunks retrieved** with the access filter enabled |
| Same 10 queries with the access filter disabled (control) | Restricted chunks would have been retrieved in **10 / 10** queries |
| Process memory (embedding model + retrieval) | ~0.60 GB RSS |

Notes: the access test runs at the vector-search level (it checks the same filter the API uses, not the HTTP route or LLM output). It is a small test on sample data and is not a security audit. Memory covers the retrieval process only, not the LLM API call or the Streamlit/FastAPI servers. End-to-end answer latency depends on the chosen LLM provider and network and is not benchmarked here.

## Architecture

```
             ┌────────────────────────┐
             │   Streamlit Frontend   │ (Port 8501)
             └───────────┬────────────┘
                         │ REST API
                         ▼
             ┌────────────────────────┐
             │    FastAPI Backend     │ (Port 8000)
             └───────────┬────────────┘
                         │
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
┌──────────────┐ ┌────────────────┐ ┌────────────────┐
│    SQLite    │ │    ChromaDB    │ │   Cloud LLM    │
│  (Auth/RBAC) │ │ (MiniLM-L6-v2) │ │ OpenAI/Gemini/ │
│              │ │                │ │      Groq      │
└──────────────┘ └────────────────┘ └────────────────┘
```

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | Streamlit 1.36 | Chat UI and login screen |
| Backend | FastAPI 0.111, Python 3.11+ | REST API, JWT-secured routes |
| Orchestration | LangChain 0.2.x | Document loaders, text splitting, prompt building |
| Embeddings | `sentence-transformers` (all-MiniLM-L6-v2) | Local embeddings, no API key |
| Vector database | ChromaDB | Embedding storage and retrieval with metadata-based access filters |
| LLM providers | OpenAI, Google Gemini (`google-genai`), Groq | Swappable answer generation |
| Relational DB | SQLite (dev) / PostgreSQL-ready (`DATABASE_URL`) | Users and roles |
| Authentication | `python-jose` (JWT), `bcrypt` | Sessions, password hashing |
| Document parsing | PyMuPDF, `python-docx`, `pandas`, `openpyxl` | PDF, DOCX, CSV/XLSX ingestion |
| Testing | Pytest, `pytest-asyncio` | Unit and integration tests |
| CI | GitHub Actions (`.github/workflows/ci.yml`) | Automated checks on push/PR |
| Deployment | Render Blueprint (`render.yaml`), Docker/Compose, Windows scripts | Cloud and local setup |

Full dependency list: [`requirements.txt`](https://github.com/shubham333k/Enterprise_RAG_Chatbot/blob/main/requirements.txt).

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/shubham333k/Enterprise_RAG_Chatbot.git
cd Enterprise_RAG_Chatbot
python -m venv venv

# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Set your provider and API key in `.env`. Groq and Gemini offer free tiers:

```
LLM_PROVIDER=groq

OPENAI_API_KEY=your-openai-key-here
GEMINI_API_KEY=your-gemini-key-here
GROQ_API_KEY=your-groq-key-here
```

> LLM providers retire models over time (for example, Groq's `llama-3.1-8b-instant` and Gemini 1.5 Flash are no longer served). If a request fails with a "model not found" error, set `GROQ_MODEL`, `GEMINI_MODEL` or `OPENAI_MODEL` in `.env` to a model that is currently available.

Other settings (see `.env.example` for the full list):

| Variable | Default | Purpose |
|---|---|---|
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local embedding model |
| `CHROMA_PERSIST_DIR` | `./data/chroma_db` | Vector store location |
| `DATABASE_URL` | `sqlite:///./data/enterprise_rag.db` | Use a `postgresql://...` URL in production |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `700` / `125` | Chunking strategy |
| `TOP_K_DEFAULT` | `5` | Chunks retrieved per query |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | JWT session length |
| `RATE_LIMIT_PER_MINUTE` | `30` | Basic API rate limiting |
| `MAX_UPLOAD_SIZE_MB` | `50` | Maximum upload size |

### 3. Seed demo users

```bash
python scripts/seed_users.py
```

| Username | Password | Role | Access scope |
| --- | --- | --- | --- |
| `admin` | `admin123` | `admin` | All documents |
| `hr_user` | `hr123` | `hr` | HR + Public |
| `eng_user` | `eng123` | `engineering` | Engineering + Public |
| `sales_user` | `sales123` | `sales` | Sales + Public |
| `employee` | `emp123` | `employee` | Public only |

> These are demo credentials for local evaluation only. Change every password and the `SECRET_KEY` before exposing the app on a network.

### 4. Ingest the sample documents

`batch_ingest.py` applies one access level to every file in a folder, so ingest each document from its own folder:

```bash
python scripts/batch_ingest.py --dir data/raw/hr --department hr --access_level hr
python scripts/batch_ingest.py --dir data/raw/engineering --department engineering --access_level engineering
python scripts/batch_ingest.py --dir data/raw/sales --department sales --access_level sales
python scripts/batch_ingest.py --dir data/raw/public --department public --access_level public
```

Copy each file from `data/sample_docs/` into the matching `data/raw/<department>/` folder first. You can also upload documents from the Streamlit UI.

### 5. Run the application

```bash
# Backend
uvicorn app.api.main:app --port 8000

# Frontend (separate terminal)
streamlit run app/ui/streamlit_app.py --server.port 8501
```

Open `http://localhost:8501` and log in. On Windows, `setup.bat` (once) and `start.bat` (every run) do the same.

## Project Structure

```
Enterprise_RAG_Chatbot/
├── app/
│   ├── api/            # FastAPI routes, JWT security, DB sessions, config
│   ├── db/             # SQL models (SQLite/PostgreSQL)
│   ├── rag/
│   │   ├── embeddings/     # Local all-MiniLM-L6-v2 embedder
│   │   ├── generation/     # Multi-provider LLM client and answer generation
│   │   ├── guardrails/     # Access control, PII masking, hallucination checks
│   │   └── vectorstores/   # ChromaDB store
│   ├── ui/             # Streamlit interface
│   └── tests/          # Pytest suite (auth, chunker, loaders, retrieval)
├── data/
│   ├── raw/            # Ingested documents
│   └── sample_docs/    # Sample documents
├── scripts/            # seed_users, batch_ingest, eval_rag, enterprise_rag_eval
├── deployment/         # Dockerfiles, docker-compose, Nginx config
├── .github/workflows/  # CI (ci.yml)
└── render.yaml         # Render Blueprint
```

## API Reference

| Resource | URL |
|---|---|
| Backend base URL | `http://localhost:8000` |
| Interactive Swagger docs | `http://localhost:8000/docs` |
| Health check | `http://localhost:8000/health` |

## Security and Access Control

- **JWT authentication:** stateless access tokens (`python-jose`, HS256 by default) with configurable expiry.
- **Password hashing:** `bcrypt`; passwords are never stored in plain text.
- **RBAC:** five seeded roles (`admin`, `hr`, `engineering`, `sales`, `employee`). Retrieval is filtered by role before chunks reach the LLM.
- **PII masking:** emails, phone numbers and similar data are masked by the guardrails pipeline.
- **Hallucination checks:** heuristic checks in `app/rag/guardrails/hallucination_checks.py` flag answers that are not grounded in the retrieved context.
- **Rate limiting:** per-minute request throttling via `RATE_LIMIT_PER_MINUTE`.
- **Secrets:** credentials and API keys are read from environment variables. Replace `SECRET_KEY` with a long random value outside local development.

## Deployment (Render)

The repository includes a `render.yaml` Blueprint:

1. Push the repository to your GitHub account.
2. In the Render dashboard, choose **New** > **Blueprint** and connect the repository.
3. Set `LLM_PROVIDER` and the matching API key (`GROQ_API_KEY`, `GEMINI_API_KEY` or `OPENAI_API_KEY`).
4. Deploy.

The blueprint defines two web services (`enterprise-rag-api`, a FastAPI backend with a `/health` check and a persistent disk mounted at `/data` for ChromaDB and uploads, and `enterprise-rag-ui`, the Streamlit frontend) and generates `SECRET_KEY` automatically. Check Render's current pricing for the selected plan.

## Testing and Evaluation

**Automated tests**

```bash
python -m pytest -q
```

**Retrieval and access-control evaluation** (ingest the sample documents first, see Quick Start):

```bash
# RBAC leak test + memory (no LLM API key needed)
python scripts/enterprise_rag_eval.py --skip-llm

# Adds answer latency, expected-source hit rate and no-answer handling (needs an LLM key in .env)
python scripts/enterprise_rag_eval.py
```

`scripts/eval_rag.py` is a smaller 5-question smoke evaluation.

## Limitations

- Access control is enforced through vector-store metadata filters and has been tested on a small sample corpus, not audited.
- Hallucination and PII checks are heuristic and can miss cases.
- The default seeded credentials are for demos only.
- Answer quality and latency depend on the selected LLM provider and model.

## Contributing

Contributions are welcome. Fork the repository, create a feature branch, make sure `python -m pytest -q` passes, and open a pull request.

## License

MIT License. See [`LICENSE`](https://github.com/shubham333k/Enterprise_RAG_Chatbot/blob/main/LICENSE).

Built by [Shubham Kumar](https://github.com/shubham333k).