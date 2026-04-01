"""HTTP wrapper for the existing voice-agent LangGraph workflow.

Run this module from the ``backend/feature/voice-agent`` directory so the
feature's local ``core`` / ``voice`` packages resolve exactly the same way
they do in the existing CLI workflow.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator


def _load_env_files() -> None:
    """Load repo and feature env files without overriding local settings."""
    feature_dir = Path(__file__).resolve().parent
    backend_dir = feature_dir.parents[1]
    repo_root = feature_dir.parents[2]

    load_dotenv(repo_root / ".env", override=False)
    load_dotenv(repo_root / ".env.local", override=False)
    load_dotenv(backend_dir / ".env", override=False)
    load_dotenv(backend_dir / ".env.local", override=False)
    load_dotenv(feature_dir / ".env", override=False)
    load_dotenv(feature_dir / ".env.local", override=True)


_load_env_files()

from core.graph import clear_session, run_turn
from voice.stt import WhisperSTT


class VoiceTurnRequest(BaseModel):
    message: str = Field(..., description="Transcript text captured on the client.")
    session_id: str = Field("default", description="Conversation identifier.")
    user_id: str | None = Field(None, description="Authenticated user identifier.")

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be blank")
        return stripped


class VoiceTurnResponse(BaseModel):
    status: Literal["success"]
    user_input: str
    response_text: str
    template_data: dict | None = None
    ui_action: dict | None = None
    voice_confirm: bool = False
    voice_cancel: bool = False


class ClearSessionRequest(BaseModel):
    session_id: str = Field(..., min_length=1)


app = FastAPI(title="Voice Agent API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _execute_voice_turn(
    *,
    user_input: str,
    session_id: str,
    user_id: str | None = None,
    attached_files: list[dict] | None = None,
) -> VoiceTurnResponse:
    try:
        result = await run_turn(
            user_input,
            session_id=session_id,
            user_id=user_id,
            attached_files=attached_files,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return VoiceTurnResponse(
        status="success",
        user_input=user_input,
        response_text=result["response_text"],
        template_data=result.get("template_data"),
        ui_action=result.get("ui_action"),
        voice_confirm=result.get("voice_confirm", False),
        voice_cancel=result.get("voice_cancel", False),
    )


@app.post("/voice-agent/turn", response_model=VoiceTurnResponse)
async def voice_turn(payload: VoiceTurnRequest) -> VoiceTurnResponse:
    return await _execute_voice_turn(
        user_input=payload.message,
        session_id=payload.session_id,
        user_id=payload.user_id,
        attached_files=None,
    )


@app.post("/voice-agent/audio-turn", response_model=VoiceTurnResponse)
async def voice_audio_turn(
    file: UploadFile = File(...),
    session_id: str = Form("default"),
    user_id: str | None = Form(None),
    attached_files: str = Form("[]"),
) -> VoiceTurnResponse:
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="audio file must not be empty")

    safe_filename = Path(file.filename or "utterance.webm").name

    try:
        whisper = WhisperSTT()
        transcript = (await whisper.transcribe(audio_bytes, filename=safe_filename)).strip()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not transcript:
        return VoiceTurnResponse(
            status="success",
            user_input="",
            response_text="",
        )

    try:
        parsed_files = json.loads(attached_files) if attached_files else []
    except (json.JSONDecodeError, TypeError):
        parsed_files = []
    if not isinstance(parsed_files, list):
        parsed_files = []

    return await _execute_voice_turn(
        user_input=transcript,
        session_id=session_id,
        user_id=user_id,
        attached_files=parsed_files,
    )


@app.post("/voice-agent/session/clear")
async def clear_voice_session(payload: ClearSessionRequest) -> dict[str, str]:
    clear_session(payload.session_id)
    return {"status": "success", "session_id": payload.session_id}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "message": "Voice Agent API is running", "version": "1.0.0"}


if __name__ == "__main__":
    uvicorn.run(
        "server:app",
        host="127.0.0.1",
        port=8010,
        reload=True,
    )
