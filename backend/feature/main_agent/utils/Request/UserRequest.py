from pydantic import BaseModel

class UserRequest(BaseModel):
    message: str
    session_id: str
    
class HumanFeedbackRequest(BaseModel):
    message: str
    session_id: str