from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv


def _load_env_files() -> None:
    """Load repo and backend env files without overriding shell values."""
    backend_dir = Path(__file__).resolve().parent
    repo_root = backend_dir.parent

    load_dotenv(repo_root / ".env", override=False)
    load_dotenv(repo_root / ".env.local", override=False)
    load_dotenv(backend_dir / ".env", override=False)
    load_dotenv(backend_dir / ".env.local", override=True)


_load_env_files()

import re

import uvicorn
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from core.graph.agent_orchestrator_builder import agent_orchestrator, resume_agent_orchestrator
from core.utils.exceptions import InterruptException
from core.api_contract.request_models import UserRequest, HumanFeedbackRequest, FinanceDirectRequest, QuickActionItem, QuickActionsResponse
from database.supabase.repo.quick_action_repo import QuickActionRepo
from finance_agent.graph.finance_agent_flow import finance_agent_flow
from api.services.dashboard_service import get_dashboard_jobs, get_dashboard_quotations, get_job_detail
from api.controllers.job_controller import router as job_router
try:
    from feature.reconcile_engine.core.reconcile_api import reconciliation_dashboard_router
except ImportError as _e:
    print(f"[WARN] reconcile_engine not available: {_e}")
    reconciliation_dashboard_router = None

# Create FastAPI app
app = FastAPI(title="Main Flow", version="1.0.0")
router = APIRouter(prefix="/agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def extract_response(response):
    """
    Extract status and message from the flow result.
    Returns: (status, message)

    Normalizes displayable statuses (unclear, greeting, empty) to "success"
    so the frontend can handle them uniformly.
    """
    if response is None:
        return "fail", "Internal error: No response generated."

    if isinstance(response, str):
        return "success", response

    if isinstance(response, dict):
        # Aggregation agent returns {"status": "...", "messages": "..."}
        raw_status = response.get("status", "success")
        message = response.get("messages") or response.get("message") or response.get("final_response")

        # Normalize displayable statuses to "success"
        # Only keep "fail" and "error" as non-success statuses
        if raw_status in ("fail", "error"):
            status = "fail"
        else:
            status = "success"

        if message:
            return status, message

    # Fallback
    return "success", str(response) if response else "No response"


_TEMPLATE_KW = re.compile(r"\btemplate\b", re.IGNORECASE)
_TEMPLATE_ACTION = re.compile(
    r"\b(create|generate|make|build|parse|produce)\b", re.IGNORECASE,
)


def _is_template_create_intent(text: str) -> bool:
    return bool(_TEMPLATE_KW.search(text) and _TEMPLATE_ACTION.search(text))


@router.post("/agent-orchestrator")
def call_main_flow(user_request: UserRequest):
    print(f"[API] New Request: {user_request.session_id} | {user_request.message}\n")

    # Short-circuit: template-create intent → redirect to Library uploader
    if _is_template_create_intent(user_request.message):
        print("[API] Template-create intent detected, returning ui_action redirect")
        return {
            "status": "success",
            "result": (
                "Sure! I'll open the template creator for you. "
                "Upload your document there and the system will build a reusable template from it."
            ),
            "ui_action": {
                "type": "navigate",
                "path": "/library",
                "state": {"openCreateTemplate": True},
            },
        }

    try:
        # 1. EXECUTE THE FLOW
        result = agent_orchestrator(user_request)

        # 2. Check if main_flow returned an interrupt dict
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result

        # 3. HANDLE SUCCESS (Normal Completion)
        status, message = extract_response(result)
        return {
            "status": status,
            "result": message
        }

    except InterruptException as e:
        print(f"[API] ⏸️ Flow Interrupted (Custom)")
        interrupt_value = getattr(e, 'value', str(e))
        return {
            "status": "interrupt",
            "result": interrupt_value
        }

    except Exception as e:
        print(f"[API] ❌ Error: {e}")
        return {
            "status": "fail",
            "result": str(e)
        }


@router.post("/finance")
def call_finance_direct(req: FinanceDirectRequest):
    print(f"[API] Finance Direct: {req.session_id} | intent={req.intent} | {req.message}\n")

    try:
        payload = {
            "user_input": req.message,
            "intents": [req.intent],
            "session_id": req.session_id,
        }
        result = finance_agent_flow(payload)

        # Check if finance flow returned an interrupt dict
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result

        # Normal completion
        status, message = extract_response(result)
        return {
            "status": status,
            "result": message,
        }

    except Exception as e:
        print(f"[API] Error (finance direct): {e}")
        return {
            "status": "fail",
            "result": str(e),
        }


_quick_action_repo = QuickActionRepo()

@router.get("/quick-actions")
def get_quick_actions():
    rows = _quick_action_repo.get_active_actions()
    return QuickActionsResponse(actions=[QuickActionItem(**r) for r in rows]).model_dump()


@router.get("/dashboard/jobs")
def list_dashboard_jobs():
    return {"jobs": get_dashboard_jobs()}


@router.get("/dashboard/quotations")
def list_dashboard_quotations():
    return {"quotations": get_dashboard_quotations()}


@router.get("/dashboard/jobs/{job_id}")
def get_dashboard_job_detail(job_id: int):
    job = get_job_detail(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return {"job": job}


app.include_router(router)
app.include_router(job_router)
if reconciliation_dashboard_router:
    app.include_router(reconciliation_dashboard_router)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "message": "Main Flow API is running",
        "version": "1.0.0"
    }


if __name__ == '__main__':
    uvicorn.run(
        "main_server:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )