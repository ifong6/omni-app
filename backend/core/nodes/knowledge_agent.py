from ..state.agent_orchestrator_state import AgentOrchestratorState
from util_services import language


def knowledge_agent_node(state: AgentOrchestratorState) -> dict:
    """
    Invokes the knowledge engine subgraph to answer questions about app capabilities.

    Contract:
    - Reads: user_input, session_id
    - Writes: agent_responses_summary (with knowledge_agent key), routed_agents, no_subagent_needed
    - Routes to: response_generator (static edge)
    """
    try:
        print("[invoke][node][knowledge_agent_node]")
        print(f"  [DEBUG] User query: {state.user_input}")
        # Lazy import - knowledge_engine may not be available yet
        from feature.knowledge_engine import knowledge_graph
        from feature.knowledge_engine.state import KnowledgeState

        # Prepare input for knowledge subgraph
        response_language = language.reply_language(state.session_id, state.user_input)
        knowledge_input = KnowledgeState(
            user_query=state.user_input,
            session_id=state.session_id,
            response_language=response_language
        )

        # Invoke the knowledge subgraph
        result = knowledge_graph.invoke(knowledge_input)

        print(f"  [DEBUG] Knowledge answer: {result.get('answer', '')[:100]}...")
        print(f"  [DEBUG] Sources: {result.get('sources_used', [])}")

        # Convert knowledge response to agent response format
        agent_response = {
            "status": "success",
            "message": result.get("answer", ""),
            "data": {
                "sources": result.get("sources_used", []),
                "confidence": result.get("confidence", 0.9)
            }
        }

        # Handle clarification needs
        if result.get("needs_clarification"):
            agent_response["status"] = "interrupt"
            agent_response["needs_clarification"] = True
            agent_response["missing_fields"] = ["clarification"]
            agent_response["clarification_questions"] = [result.get("clarification_question", "")]

        # Store in agent_responses_summary for the response generator
        return {
            "routed_agents": [],
            "no_subagent_needed": True,
            "agent_responses_summary": {
                "knowledge_agent": agent_response
            }
        }

    except Exception as e:
        print(f"[error][node][knowledge_agent_node] {str(e)}")
        import traceback
        traceback.print_exc()

        return {
            "routed_agents": [],
            "no_subagent_needed": True,
            "agent_responses_summary": {
                "knowledge_agent": {
                    "status": "error",
                    "message": f"I encountered an error: {str(e)}. Please try rephrasing your question."
                }
            }
        }
