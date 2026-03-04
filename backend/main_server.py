import uvicorn
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from core.graph.agent_orchestrator_builder import agent_orchestrator, resume_agent_orchestrator
from core.utils.exceptions import InterruptException
from core.api_contract.request_models import UserRequest, HumanFeedbackRequest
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


@router.post("/agent-orchestrator")
def call_main_flow(user_request: UserRequest):
    print(f"[API] New Request: {user_request.session_id} | {user_request.message}\n")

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


app.include_router(router)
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