import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langgraph.errors import GraphInterrupt

from feature.main_agent.main_flow import main_flow, resume_main_flow
from feature.main_agent.utils.Exception.InterrutpException import InterruptException
# We don't need to import InterruptException here anymore,
# because main_flow catches it and returns a dict.
from feature.main_agent.utils.Request.UserRequest import UserRequest, HumanFeedbackRequest

# Create FastAPI app
app = FastAPI(title="Main Flow", version="1.0.0")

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


@app.post("/call-main-flow")
def call_main_flow(user_request: UserRequest):
    print(f"[API] New Request: {user_request.session_id} | {user_request.message}\n")

    try:
        # 1. EXECUTE THE FLOW
        result = main_flow(user_request)

        # 2. Check if main_flow returned an interrupt dict
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result

        # 3. HANDLE SUCCESS (Normal Completion)
        status, message = extract_response(result)
        return {
            "status": status,
            "result": message
        }

    # 3. HANDLE INTERRUPT (The missing link!)
    except GraphInterrupt as e:
        print(f"[API] ⏸️ Flow Interrupted (Native)")
        # Extract the interrupt value passed from orchestrator
        # e.args[0] contains the dict with needsHumanFeedback=True
        interrupt_value = e.args[0] if e.args else {}

        return {
            "status": "interrupt",  # Matches frontend check
            "result": interrupt_value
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

#
# @app.post("/resume-flow")
# def resume_flow(human_feedback: HumanFeedbackRequest):
#     print(f"[API] Resume Request: {human_feedback.session_id} | {human_feedback.message}\n")
#
#     try:
#         result = resume_main_flow(human_feedback)
#
#         # Handle Interrupts or Errors
#         if isinstance(result, dict) and result.get("status") in ["interrupt", "error", "fail"]:
#             return result
#
#         # Handle Success
#         status, message = extract_response(result)
#         return {
#             "status": status,
#             "result": message
#         }
#
#     except Exception as e:
#         print(f"[API ERROR] resume-flow: {str(e)}")
#         return {
#             "status": "fail",
#             "result": f"Internal Server Error: {str(e)}"
#         }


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