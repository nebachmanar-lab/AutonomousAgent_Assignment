# Agent Registry and Usage API

A FastAPI service where AI agents register, become searchable and have their usage tracked.

## Features

- **Registry:** unique agent names, with tags generated from the description (no LLM)
- **Search:** find agents by keyword
- **Usage tracking:** total units per target agent
- **Idempotency:** a repeated `request_id` is counted only once
- **Validation:** unknown target agents and invalid input are rejected

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/agents` | Register an agent |
| GET | `/agents` | List agents |
| GET | `/search?q=` | Search agents |
| POST | `/usage` | Log usage |
| GET | `/usage-summary` | Totals per agent |

## Usage

```bash
pip install fastapi uvicorn
uvicorn main:app --reload
```

Documentation: http://localhost:8000/docs

```json
POST /usage
{"caller": "AgentA", "target": "AgentB", "units": 10, "request_id": "abc-1"}
```

Data is stored in memory and is lost on restart. `test_demo.py` is a standalone demonstration with its own copy of the logic.
