import boto3
import os
import json
from typing import Dict, Any
from dotenv import load_dotenv

class AWSBedrockModels:
    def __init__(self, region_name: str = None, model_id: str = "anthropic.claude-3-5-sonnet-20240620-v1:0"):
        """
        Initializes Bedrock with credentials from .env and sets up JSON schema.
        """
        # Load environment variables from .env file
        load_dotenv()
        
        # Boto3 automatically looks for AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY
        self.region = region_name or os.getenv("AWS_BEDROCK_REGION", "us-east-1")
        self.client = boto3.client("bedrock-runtime", region_name=self.region)
        self.model_id = model_id

        # Define the structure for bank data extraction
        self.financial_schema = {
            "type": "object",
            "properties": {
                "account_holder": {"type": "string", "description": "Name on the account"},
                "currency": {"type": "string", "description": "USD, EUR, etc."},
                "total_deposits": {"type": "number"},
                "total_withdrawals": {"type": "number"},
                "ending_balance": {"type": "number"},
                "transactions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "date": {"type": "string"},
                            "amount": {"type": "number"},
                            "description": {"type": "string"}
                        }
                    }
                }
            },
            "required": ["account_holder", "ending_balance"]
        }

    def _get_file_extension(self, file_path: str) -> str:
        return os.path.splitext(file_path)[1].lower().replace(".", "")

    def _prepare_content(self, file_path: str, prompt: str):
        """Detects file type and prepares the API payload."""
        ext = self._get_file_extension(file_path)
        with open(file_path, "rb") as f:
            file_bytes = f.read()

        content = [{"text": prompt}]
        
        # Handle Images
        if ext in ["png", "jpg", "jpeg", "webp"]:
            content.append({
                "image": {
                    "format": "jpeg" if ext == "jpg" else ext,
                    "source": {"bytes": file_bytes}
                }
            })
        # Handle Documents
        elif ext in ["xlsx", "xls", "pdf", "csv"]:
            content.append({
                "document": {
                    "name": "StatementFile",
                    "format": ext,
                    "source": {"bytes": file_bytes}
                }
            })
        else:
            raise ValueError(f"Extension .{ext} is not supported.")
            
        return content

    def analyze_to_json(self, file_path: str) -> Dict[Any, Any]:
        """
        Extracts financial data and returns a Python dictionary (JSON).
        """
        prompt = "Extract the financial summary and transaction list from this file."
        
        # Force the model to use the 'tool' (JSON schema)
        tool_config = {
            "tools": [{
                "toolSpec": {
                    "name": "bank_data_extractor",
                    "description": "Extracts bank details into structured JSON.",
                    "inputSchema": {"json": self.financial_schema}
                }
            }],
            "toolChoice": {"tool": {"name": "bank_data_extractor"}}
        }

        try:
            response = self.client.converse(
                modelId=self.model_id,
                messages=[{"role": "user", "content": self._prepare_content(file_path, prompt)}],
                toolConfig=tool_config,
                inferenceConfig={"temperature": 0} # Precise extraction
            )

            # Retrieve the structured input from the tool use
            output_content = response["output"]["message"]["content"]
            json_data = next(item["toolUse"]["input"] for item in output_content if "toolUse" in item)
            return json_data

        except Exception as e:
            return {"status": "error", "message": str(e)}

# --- Execution ---
if __name__ == "__main__":
    # Initialize class (loads .env automatically)
    bedrock_app = AWSBedrockModels()
    
    # Path to your image or excel file
    target_file = "bank_statement.xlsx" 
    
    if os.path.exists(target_file):
        result = bedrock_app.analyze_to_json(target_file)
        print(json.dumps(result, indent=4))
    else:
        print(f"File {target_file} not found. Please place it in the script directory.")