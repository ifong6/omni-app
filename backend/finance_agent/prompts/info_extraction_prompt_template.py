from pydantic import BaseModel

class InfoExtractionOutput(BaseModel):
    extracted_info: dict[str, str]
    missing_fields: list[str]
    human_clarification_flag: bool
    messages: str

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.finance.info_extraction

