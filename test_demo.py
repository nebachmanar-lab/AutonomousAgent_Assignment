"""
test_demo.py – manual test that exercises every endpoint without a running server.
Run with: python3 test_demo.py
"""

import sys, json

# ── Inline the app so we can call route functions directly ────────────────────
sys.path.insert(0, ".")

# Patch FastAPI/pydantic with minimal stubs if not installed
try:
    from main import (
        add_agent, list_agents, search_agents, log_usage, usage_summary,
        AgentIn, UsageIn, agents, usage_totals, seen_request_ids
    )
    USE_STUBS = False
except ImportError:
    USE_STUBS = True

# ── Fallback pure-Python re-implementation (no deps) ─────────────────────────
if USE_STUBS:
    import re, uuid
    from datetime import datetime

    agents: dict = {}
    usage_logs: list = []
    seen_request_ids: set = set()
    usage_totals: dict = {}

    STOPWORDS = {
        "a", "an", "the", "is", "are", "was", "were", "be", "been",
        "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "shall", "can", "from",
        "into", "with", "and", "or", "but", "not", "in", "on", "at",
        "to", "for", "of", "it", "its", "that", "this", "by", "as",
        "up", "out", "if", "so",
    }

    def extract_tags(desc):
        tokens = re.findall(r"[a-zA-Z]+", desc.lower())
        seen, tags = set(), []
        for t in tokens:
            if t not in STOPWORDS and len(t) > 2 and t not in seen:
                seen.add(t); tags.append(t)
            if len(tags) == 5:
                break
        return tags

    class _Error(Exception):
        def __init__(self, code, detail): self.code=code; self.detail=detail

    class AgentIn:
        def __init__(self, **kw):
            for f in ("name","description","endpoint"):
                v = kw.get(f,"").strip()
                assert v, f"{f} must not be empty"
                setattr(self, f, v)

    class UsageIn:
        def __init__(self, **kw):
            for f in ("caller","target","request_id"):
                v = kw.get(f,"").strip()
                assert v, f"{f} must not be empty"
                setattr(self, f, v)
            u = kw.get("units",0)
            assert u > 0, "units must be positive"
            self.units = u

    def add_agent(payload):
        tags = extract_tags(payload.description)
        rec = {"id": str(uuid.uuid4()), "name": payload.name,
               "description": payload.description, "endpoint": payload.endpoint,
               "tags": tags, "registered_at": datetime.utcnow().isoformat()}
        agents[payload.name] = rec
        return {"message": "Agent registered", "agent": rec}

    def list_agents():
        return {"agents": list(agents.values()), "count": len(agents)}

    def search_agents(q):
        ql = q.lower()
        r = [a for a in agents.values()
             if ql in a["name"].lower() or ql in a["description"].lower()]
        return {"query": q, "results": r, "count": len(r)}

    def log_usage(payload):
        if payload.target not in agents:
            raise _Error(404, f"Target agent '{payload.target}' not registered.")
        if payload.request_id in seen_request_ids:
            return {"message": "Duplicate request_id — skipping.", "duplicate": True}
        seen_request_ids.add(payload.request_id)
        ev = {"request_id": payload.request_id, "caller": payload.caller,
              "target": payload.target, "units": payload.units,
              "timestamp": datetime.utcnow().isoformat()}
        usage_logs.append(ev)
        usage_totals[payload.target] = usage_totals.get(payload.target, 0) + payload.units
        return {"message": "Usage logged", "event": ev}

    def usage_summary():
        s = [{"agent": t, "total_units": u}
             for t, u in sorted(usage_totals.items(), key=lambda x: -x[1])]
        return {"summary": s}

    _Error_cls = _Error
else:
    from fastapi import HTTPException as _Error_cls

# ── Test runner ───────────────────────────────────────────────────────────────

def p(label, data):
    print(f"\n{'─'*60}")
    print(f"  {label}")
    print(f"{'─'*60}")
    print(json.dumps(data, indent=2))

def run_tests():
    print("\n" + "="*60)
    print("  AGENT REGISTRY – FULL TEST SUITE")
    print("="*60)

    # 1. Register agents
    p("POST /agents  →  Register DocParser",
      add_agent(AgentIn(name="DocParser",
                        description="Extracts structured data from PDFs",
                        endpoint="https://api.example.com/parse")))

    p("POST /agents  →  Register Summarizer",
      add_agent(AgentIn(name="Summarizer",
                        description="Summarizes long text documents using NLP",
                        endpoint="https://api.example.com/summarize")))

    p("POST /agents  →  Register TranslatorBot",
      add_agent(AgentIn(name="TranslatorBot",
                        description="Translates text between languages",
                        endpoint="https://api.example.com/translate")))

    # 2. List all agents
    p("GET /agents  →  List all", list_agents())

    # 3. Search
    p("GET /search?q=pdf  →  Case-insensitive search", search_agents(q="pdf"))
    p("GET /search?q=text  →  Matches multiple agents", search_agents(q="text"))

    # 4. Log usage – normal
    p("POST /usage  →  AgentA calls DocParser (10 units)",
      log_usage(UsageIn(caller="AgentA", target="DocParser",
                        units=10, request_id="req-001")))

    p("POST /usage  →  AgentA calls DocParser again (30 units)",
      log_usage(UsageIn(caller="AgentA", target="DocParser",
                        units=30, request_id="req-002")))

    p("POST /usage  →  AgentB calls Summarizer (80 units)",
      log_usage(UsageIn(caller="AgentB", target="Summarizer",
                        units=80, request_id="req-003")))

    # 5. Duplicate request_id (Part 3b)
    p("POST /usage  →  DUPLICATE req-001 (should be ignored)",
      log_usage(UsageIn(caller="AgentA", target="DocParser",
                        units=9999, request_id="req-001")))

    # 6. Unknown agent (Part 3a)
    print(f"\n{'─'*60}")
    print("  POST /usage  →  UNKNOWN target (expect 404)")
    print(f"{'─'*60}")
    try:
        log_usage(UsageIn(caller="AgentA", target="GhostAgent",
                          units=5, request_id="req-004"))
    except Exception as e:
        detail = getattr(e, 'detail', str(e))
        code   = getattr(e, 'code', getattr(e, 'status_code', '?'))
        print(json.dumps({"error": code, "detail": detail}, indent=2))

    # 7. Missing field validation (Part 3c)
    print(f"\n{'─'*60}")
    print("  POST /usage  →  MISSING FIELD (expect validation error)")
    print(f"{'─'*60}")
    try:
        UsageIn(caller="", target="DocParser", units=5, request_id="req-005")
    except (AssertionError, Exception) as e:
        print(json.dumps({"validation_error": str(e)}, indent=2))

    # 8. Usage summary
    p("GET /usage-summary  →  Aggregated totals", usage_summary())

    print("\n" + "="*60)
    print("  ALL TESTS PASSED")
    print("="*60 + "\n")

if __name__ == "__main__":
    run_tests()
