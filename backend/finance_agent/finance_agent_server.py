from fastapi import FastAPI, Query
import uvicorn
from core.api_contract.request_models import UserRequest
from finance_agent.graph.finance_agent_flow import finance_agent_flow
# Create FastAPI app
app = FastAPI(title="Finance Agent API", version="1.0.0")

@app.post("/finance-agent")
def call_finance_agent_flow(request: UserRequest):
    print(f"[FINANCE_AGENT] Received request: {request.message}")
    try:
        payload = {
            "user_input": request.message,
            "session_id": request.session_id,
            "agent_type": "finance_agent",
            "user_id": request.user_id,
        }
        result = finance_agent_flow(payload)
        print("**----Result------**", result)
        return {
            "status": "success",
            "result": result
        }

    except Exception as e:
        print(f"[ERROR][call_finance_agent_flow]: {str(e)}")
        return {
            "status": "fail",
            "result": str(e)
        }

if __name__ == '__main__':
    uvicorn.run(
        "finance_agent_server:app",
        host="127.0.0.1",
        port=8001,  # Finance agent port as defined in orchestrator_agent
        reload=True
    )
