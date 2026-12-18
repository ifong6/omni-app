from ..state.agent_orchestrator_state import AgentOrchestratorState
from ..prompts.pre_orchestrator_logger_prompt import (
    PRE_ORCHESTRATOR_LOGGER_PROMPT,
    PreOrchestratorLoggerOutput
)
from util_services.llm_wrapper import invoke_llm, workflow_model
# TODO: implement FlowRepo and FlowCreate - these are external dependencies
# from app.finance_agent.repository.flow_repo import FlowRepo
# from app.finance_agent.models.flow import FlowCreate


def pre_orchestrator_logger_node(state: AgentOrchestratorState):
    """
    Logs orchestrator state before worker delegation (debugging/analytics).

    Contract:
    - Reads: identified_agents, user_input, session_id, flow_uuid
    - Writes: (none - logging only)
    - Routes to: (next node in pipeline)
    """
    try:
        print("[invoke][node][pre_orchestrator_logger_node]")
        # Use flow_uuid from state (generated in agent_orchestrator.py)
        flow_uuid = state.flow_uuid
        print(f"  [DEBUG] Using flow_uuid: {flow_uuid}")

        # Extract data from state
        user_input = state.user_input or ""
        classifier_msg = state.classifier_msg or ""

        print(f"  [DEBUG] User input: {user_input[:100]}...")
        print(f"  [DEBUG] Classifier message: {classifier_msg[:100]}...")

        # Format prompt for LLM
        prompt = PRE_ORCHESTRATOR_LOGGER_PROMPT.format(
            user_input=user_input,
            classifier_message=classifier_msg
        )

        print("  [DEBUG] Invoking LLM for summarization...")
        # Use LLM to generate summary
        logger_output: PreOrchestratorLoggerOutput = invoke_llm(prompt, PreOrchestratorLoggerOutput, llm_model=workflow_model())

        summary = logger_output.summary
        user_intents = state.intents
        identified_agents = state.identified_agents

        print(f"  [DEBUG] Summary: {summary}")
        print(f"  [DEBUG] User intent(s): {user_intents}")
        print(f"  [DEBUG] Identified agents: {identified_agents}")

        # Get session_id from client.py (passed through state)
        session_id = state.session_id
        print(f"  [DEBUG] Using session_id from client: {session_id}")

        # Write to database using FlowRepo
        print("  [DEBUG] Writing to database...")
        flow_repo = FlowRepo()

        # Keep UUIDs as strings - psycopg2 will handle the conversion to uuid type
        # Avoids "can't adapt type 'UUID'" error

        flow_data: FlowCreate = {
            'id': flow_uuid,
            'session_id': session_id, 
            'identified_agents': identified_agents,
            'user_request_summary': summary
        }
        flow_repo.create(flow_data)
        print(f"  [DEBUG] ✓ Successfully logged to flow_table with UUID: {flow_uuid}")

        # Return updated state with flow_uuid
        return {
            "flow_uuid": flow_uuid
        }

    except Exception as e:
        print(f"[error][node][pre_orchestrator_logger_node] {str(e)}")
        flow_uuid = getattr(state, "flow_uuid", None)
        # Continue flow even if logging fails - don't block orchestration
        return {
            "flow_uuid": flow_uuid  # Return UUID even if logging failed
        }
