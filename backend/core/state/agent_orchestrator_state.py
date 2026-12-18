from typing import Optional, Any, Annotated
from pydantic import BaseModel, Field
from langgraph.graph.message import add_messages


class AgentOrchestratorState(BaseModel):
    # =========================
    # Core input / routing
    # =========================
    user_input: str
    identified_agents: list[str] = Field(default_factory=list)
    next_action: Optional[str] = None  # conditional routing (e.g., "validator" / "aggregation_agent")

    # =========================
    # Session tracking
    # =========================
    session_id: str  # thread_id
    flow_uuid: Optional[str] = None  # UUID for tracking this flow in database
    # Active page context forwarded from the frontend (active_quo_no / active_job_no)
    active_context: Optional[dict] = None

    # =========================
    # Validator + Clarification
    # =========================
    needs_clarification: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)

    active_agent: Optional[str] = None
    active_intent: Optional[str] = None
    active_patch: Optional[Any] = None

    # Follow-up step the assistant offered last turn (e.g. "draft a quotation for
    # JCP-26-03-1?"). Carried forward by the orchestrator checkpointer so a bare
    # "yes" or orphan details next turn resolve to the offered action.
    # Shape: {"intent": "CALL_FINANCE_AGENT", "task": "quotation", "reference": "JCP-26-03-1"}
    pending_next_step: Optional[dict] = None

    # =========================
    # Flow control / messages
    # =========================
    intents: list[str] = Field(default_factory=list)

    # ✅ 关键：messages 不能用 [] 做默认值
    messages: Annotated[list[Any], add_messages] = Field(default_factory=list)

    classifier_msg: Optional[str] = None

    # ✅ 建议用 dict：你 orchestrator 输出就是按 agent_name 聚合的
    # 若你未来真的要支持 str/None，也可以改回 Optional[Any]
    agent_responses_summary: dict[str, Any] = Field(default_factory=dict)
    routed_agents: list[str] = Field(default_factory=list)
    no_subagent_needed: bool = True

    # =========================
    # Human interaction
    # =========================
    human_feedback: list[str] = Field(default_factory=list)
    interrupt_flag: bool = False
    feedback_outcome: Optional[str] = None
    interrupted_agent: Optional[str] = None  # Tracks which agent was interrupted (for resume)

    # =========================
    # HTML / document metadata extraction
    # =========================
    document_html: Optional[str] = None
    agent1_metadata: Optional[dict[str, Any]] = None
    metadata_sanitized: Optional[dict[str, Any]] = None
    metadata_critique: Optional[dict[str, Any]] = None

    # =========================
    # Final response
    # =========================
    final_response: Optional[Any] = None
