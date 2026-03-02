from pydantic import BaseModel

class InfoExtractionOutput(BaseModel):
    extracted_info: dict[str, str]
    missing_fields: list[str]
    human_clarification_flag: bool
    messages: str

INFO_EXTRACTION_PROMPT = """
    You are an information extraction agent. 
    
    Your task is to extract the requested information from the conversation history and current user input.

    STEP 1: Extract the information from the conversation history and current user input.

        Current User Input:
        {user_input}

        Fields to Extract:
        {field_instructions}

    STEP 2: **MUST FOLLOW** THE FOLLOWING RULES:
        2.1 If a field was mentioned in previous messages, include it
        2.2 Handle pronouns and references (e.g., "that company", "it", "the project")
        2.3 Only return null for fields that are truly not mentioned anywhere
        2.4 Be thorough - check all messages for relevant information

    STEP 3: Return the output. **MUST** use InfoExtractionOutput schema:
        ```json
        {{
            "extracted_info": {{
                "<field_name_1>": "<field_value_1>",
                "<field_name_2>": "<field_value_2>",
                ...
            }},
            "missing_fields": [
                "<missing_field_name_1>",
                "<missing_field_name_2>",
                ...
            ],
            "human_clarification_flag": "<boolean>",
            "messages": "<your reasoning and thought process of your information extraction result>"
            }}
        ```
    """

