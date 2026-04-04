"""
Autonomous AI Agent Protocol - Agent Registry & Usage Platform
FastAPI application with in-memory storage
"""

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, field_validator
from typing import Optional
import uuid
from datetime import datetime
from collections import defaultdict
import re

app = FastAPI(title="Agent Registry API", version="1.0.0")

#In-memory storag
agents: dict[str, dict] = {}          # name -> agent data
usage_logs: list[dict] = []           # all usage events
seen_request_ids: set[str] = set()    # for idempotency
usage_totals: dict[str, int] = defaultdict(int)  # target -> total units


#Models
class AgentCreate(BaseModel):
    name: str
    description: str
    endpoint: str

    @field_validator("name", "description", "endpoint")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()


class UsageLog(BaseModel):
    caller: str
    target: str
    units: int
    request_id: str

    @field_validator("caller", "target", "request_id")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()

    @field_validator("units")
    @classmethod
    def units_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("units must be a positive integer")
        return v


# Part 1: Agent Registry 

@app.post("/agents", status_code=201)
def add_agent(agent: AgentCreate):
    """Register a new agent. Name must be unique."""
    if agent.name in agents:
        raise HTTPException(
            status_code=409,
            detail=f"Agent '{agent.name}' already exists."
        )

    # Auto-generate tags from description (Part 4 - Option B)
    tags = extract_keywords(agent.description)

    record = {
        "id": str(uuid.uuid4()),
        "name": agent.name,
        "description": agent.description,
        "endpoint": agent.endpoint,
        "tags": tags,
        "registered_at": datetime.utcnow().isoformat() + "Z",
    }
    agents[agent.name] = record
    return {"message": "Agent registered successfully", "agent": record}


@app.get("/agents")
def list_agents():
    """Return all registered agents."""
    return {"agents": list(agents.values()), "total": len(agents)}


@app.get("/search")
def search_agents(q: str = Query(..., description="Search keyword")):
    """Case-insensitive search against agent name OR description."""
    if not q.strip():
        raise HTTPException(status_code=400, detail="Search query 'q' must not be empty.")

    q_lower = q.lower()
    results = [
        a for a in agents.values()
        if q_lower in a["name"].lower() or q_lower in a["description"].lower()
    ]
    return {"query": q, "results": results, "count": len(results)}


#Part 2: Usage Logging

@app.post("/usage", status_code=201)
def log_usage(usage: UsageLog):
    """
    Log usage between agents.
    - Returns 404 if target agent is not registered.
    - Ignores duplicate request_id (idempotent).
    """
    # Part 3: unknown agent → error
    if usage.target not in agents:
        raise HTTPException(
            status_code=404,
            detail=f"Target agent '{usage.target}' is not registered."
        )

    # Part 3: duplicate request_id → ignore silently
    if usage.request_id in seen_request_ids:
        return {
            "message": "Duplicate request_id — usage already recorded, ignoring.",
            "request_id": usage.request_id,
            "duplicate": True,
        }

    # Record usage
    seen_request_ids.add(usage.request_id)
    usage_totals[usage.target] += usage.units

    event = {
        "request_id": usage.request_id,
        "caller": usage.caller,
        "target": usage.target,
        "units": usage.units,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    usage_logs.append(event)

    return {"message": "Usage logged successfully", "event": event}


@app.get("/usage-summary")
def usage_summary():
    """Return total units consumed per target agent."""
    summary = {name: total for name, total in usage_totals.items()}
    return {"summary": summary}


#Part 4: Keyword extraction (Option B - No LLM)
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to",
    "for", "of", "with", "by", "from", "is", "are", "was", "were",
    "it", "its", "be", "been", "being", "this", "that", "these",
    "those", "into", "as", "via", "can", "will", "has", "have",
    "data", "structured",  # too generic in this domain
}


def extract_keywords(text: str) -> list[str]:
    """
    Extract meaningful keywords from a description string.
    Steps:
      1. Lowercase and tokenise on non-alphanumeric chars.
      2. Remove stopwords and very short tokens.
      3. Deduplicate while preserving order.
    """
    tokens = re.split(r"[^a-zA-Z0-9]+", text.lower())
    seen = set()
    keywords = []
    for token in tokens:
        if len(token) > 2 and token not in STOPWORDS and token not in seen:
            seen.add(token)
            keywords.append(token)
    return keywords


#Health check

@app.get("/")
def root():
    return {"status": "ok", "message": "Agent Registry API is running."}
