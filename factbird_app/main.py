"""
main.py
-------
Factbird Support Ticket Analyzer — FastAPI Backend

No Zendesk API needed. Reads tickets from your CSV,
calls Claude AI to classify them, serves HTML pages.

Run:
    uvicorn main:app --reload --port 8000
Then open: http://localhost:8000
"""

import json
import os
import re
import html as html_lib
from pathlib import Path
from typing import Any, Dict, List

import requests
import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

load_dotenv()

app = FastAPI(title="Factbird Ticket Analyzer")
templates = Jinja2Templates(directory="templates")

# static folder is optional — create it if you want to add CSS/JS files
static_dir = Path("static")
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

# ---------------------------------------------------------------------------
# In-memory store (no DB needed)
# ---------------------------------------------------------------------------
TICKETS: List[Dict] = []
RESULTS: List[Dict] = []
PROCESSING_LOG: List[str] = []
IS_PROCESSING = False

CSV_PATH = Path(__file__).parent / "data" / "tickets.csv"

# ---------------------------------------------------------------------------
# Ticket parsing — handles the messy nested JSON from your Factbird CSV
# ---------------------------------------------------------------------------

def _clean_text(raw: str) -> str:
    t = html_lib.unescape(raw)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _extract_conversation(raw_field: str) -> Dict[str, Any]:
    s = str(raw_field).strip()
    
    # Robust unescaping for double-escaped CSV content
    s = s.replace('\\"', '"').replace('\\\\n', '\n').replace('\\n', '\n')
    # Remove leading/trailing literal quotes if they exist around the JSON
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1].replace('""', '"')

    result = {"items": [], "full_text": ""}

    # More robust regex for items: finds "item_123": "content"
    # Handles both escaped and unescaped quotes more gracefully
    items_raw = re.findall(r'"(item_\w+)":\s*"(.*?)"(?=[,}])', s, re.DOTALL)
    
    for key, val in items_raw:
        if key == "item_last":
            continue
        clean = _clean_text(val)
        if clean:
            result["items"].append({"turn": key, "text": clean})

    # Find the main summary text field
    match = re.search(r'"text":\s*"(.*?)"(?=[,}])', s, re.DOTALL)
    if match:
        result["full_text"] = _clean_text(match.group(1))

    # Construct fallback full_text if it's missing or too short but we have items
    if len(result["full_text"]) < 30 and result["items"]:
        lines = []
        for i, item in enumerate(result["items"]):
            role = "Customer" if (i + 1) % 2 == 1 else "Support"
            lines.append(f"{role}: {item['text']}")
        combined = "\n".join(lines)
        if len(combined) > len(result["full_text"]):
            result["full_text"] = combined

    return result


def load_tickets_from_csv(csv_path: str) -> List[Dict]:
    df = pd.read_csv(csv_path)
    tickets = []
    for _, row in df.iterrows():
        conv = _extract_conversation(row["Ticket Information"])
        tickets.append({
            "id": str(row["Ticket id"]),
            "conversation": conv["items"],
            "full_text": conv["full_text"],
            "num_turns": len(conv["items"]),
        })
    return tickets


# ---------------------------------------------------------------------------
# AI Classification prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a support ticket classifier for Factbird — a B2B IoT / manufacturing analytics SaaS.
Factbird sells hardware sensors (Factbird Duo) + cloud software for production monitoring.

DEFINITIONS:
- Tier 1 (Self-serve): Simple how-to, documentation links, or training issues.
- Tier 2 (Support): Configuration changes, standard troubleshooting, hardware replacements.
- Tier 3 (Engineering): Bug reports, API issues, database fixes, feature requests.

INSTRUCTIONS:
- Analyze the conversation (often in Danish/Dutch) and respond in English.
- Company Name: Extract from email domains (e.g. user@maersk.com -> Maersk) or signatures.
- Upsell Opportunity: Identify if the customer mentions wanting more sensors, new features, or expansion.
- Feature Request: Specifically list any tools, features, or improvements explicitly desired.

Analyze the support ticket conversation and return ONLY a valid JSON object:

{
  "problem_summary": "2-3 sentence English summary of the customer issue",
  "solution_summary": "2-3 sentence English summary of how it was resolved",
  "company_name": "The extracted company name or domain",
  "issue_category": one of ["Hardware / Device", "Software / Configuration", "How-To / Training", "Data / Connectivity", "Billing", "Other"],
  "issue_subcategory": "Specific sub-issue (e.g. Sensor offline, SSO setup)",
  "product_service_area": "Product area involved (e.g. Dashboard, Factbird Duo, API)",
  "root_cause": "The underlying reason for the issue",
  "suggested_action_to_stop_recurrence": "Concrete recommendation to prevent recurrence",
  "ideal_resolution_tier": one of ["Tier 1 - Self-serve", "Tier 2 - Support", "Tier 3 - Engineering"],
  "churn_risk": one of ["Low", "Medium", "High"],
  "upsell_opportunity": "Boolean or summary of the opportunity (or None)",
  "severity": one of ["Low", "Medium", "High", "Critical"],
  "feature_request": "Specific feature/improvement requested (or None)",
  "sentiment": one of ["Positive", "Neutral", "Frustrated", "Angry"],
  "language_detected": "e.g. English, Danish, Dutch",
  "confidence_score": integer 1-10
}

No markdown, no explanation — pure JSON only."""


def classify_ticket(full_text: str, api_key: str) -> Dict[str, Any]:
    prompt = f"Classify this support ticket conversation:\n\n{full_text[:3000]}\n\nReturn only the JSON."
    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 1024,
            "temperature": 0.1,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=30,
    )
    resp.raise_for_status()
    raw = resp.json()["content"][0]["text"]
    cleaned = re.sub(r"```(?:json)?", "", raw).strip().strip("`").strip()
    return json.loads(cleaned)


# ---------------------------------------------------------------------------
# Background task
# ---------------------------------------------------------------------------

def run_classification(api_key: str):
    global IS_PROCESSING, RESULTS, PROCESSING_LOG
    IS_PROCESSING = True
    RESULTS = []
    PROCESSING_LOG = []

    for i, ticket in enumerate(TICKETS):
        try:
            PROCESSING_LOG.append(f"[{i+1}/{len(TICKETS)}] Analyzing ticket #{ticket['id']}...")
            text_to_classify = ticket["full_text"].strip()
            if len(text_to_classify) < 30:
                PROCESSING_LOG.append(f"  WARNING Skipped #{ticket['id']} — too short ({len(text_to_classify)} chars)")
                continue
            classification = classify_ticket(text_to_classify, api_key)
            score = classification.get("confidence_score", 0)
            RESULTS.append({
                **ticket,
                **classification,
                "status": "auto" if score >= 7 else "review",
            })
            icon = "OK" if score >= 7 else "REVIEW"
            PROCESSING_LOG.append(
                f"  [{icon}] #{ticket['id']} — {classification.get('issue_category', '?')} — score {score}/10"
            )
        except Exception as e:
            PROCESSING_LOG.append(f"  ERROR #{ticket['id']} — {str(e)[:80]}")

    IS_PROCESSING = False
    PROCESSING_LOG.append(f"Done! Classified {len(RESULTS)} of {len(TICKETS)} tickets.")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup():
    global TICKETS
    if CSV_PATH.exists():
        TICKETS = load_tickets_from_csv(str(CSV_PATH))


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    return templates.TemplateResponse("index.html", {
        "request": request,
        "ticket_count": len(TICKETS),
        "result_count": len(RESULTS),
        "is_processing": IS_PROCESSING,
        "has_api_key": bool(api_key),
        "log": PROCESSING_LOG[-20:],
    })


@app.post("/upload-csv")
async def upload_csv(request: Request):
    global TICKETS
    import io
    body = await request.body()
    df = pd.read_csv(io.BytesIO(body))
    tickets = []
    for _, row in df.iterrows():
        conv = _extract_conversation(row["Ticket Information"])
        tickets.append({
            "id": str(row["Ticket id"]),
            "conversation": conv["items"],
            "full_text": conv["full_text"],
            "num_turns": len(conv["items"]),
        })
    TICKETS = tickets
    
    # Save to disk so it survives restarts
    CSV_PATH.parent.mkdir(exist_ok=True, parents=True)
    df.to_csv(CSV_PATH, index=False)
    
    return JSONResponse({"loaded": len(TICKETS)})


@app.post("/run-analysis")
async def run_analysis(background_tasks: BackgroundTasks, request: Request):
    global IS_PROCESSING
    if IS_PROCESSING:
        return JSONResponse({"error": "Already running"}, status_code=400)
    if not TICKETS:
        return JSONResponse({"error": "No tickets loaded"}, status_code=400)
    body = await request.json()
    api_key = body.get("api_key") or ""
    # If the frontend sent the placeholder or nothing, use the env var
    if not api_key or "loaded from .env" in api_key:
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
    
    api_key = api_key.strip("'\"")
    if not api_key:
        return JSONResponse({"error": "No API key provided"}, status_code=400)
    background_tasks.add_task(run_classification, api_key)
    return JSONResponse({"started": True, "tickets": len(TICKETS)})


@app.get("/status")
async def status():
    return JSONResponse({
        "is_processing": IS_PROCESSING,
        "ticket_count": len(TICKETS),
        "result_count": len(RESULTS),
        "log": PROCESSING_LOG[-20:],
    })


@app.get("/results")
async def get_results():
    return JSONResponse({"results": RESULTS, "total": len(RESULTS)})


@app.get("/ticket/{ticket_id}", response_class=HTMLResponse)
async def ticket_detail(request: Request, ticket_id: str):
    result = next((r for r in RESULTS if r["id"] == ticket_id), None)
    raw_ticket = next((t for t in TICKETS if t["id"] == ticket_id), None)
    if not result and not raw_ticket:
        raise HTTPException(404, "Ticket not found")
    return templates.TemplateResponse("ticket_detail.html", {
        "request": request,
        "result": result,
        "ticket": raw_ticket or result,
    })


@app.get("/analytics", response_class=HTMLResponse)
async def analytics(request: Request):
    return templates.TemplateResponse("analytics.html", {
        "request": request,
        "result_count": len(RESULTS),
    })
