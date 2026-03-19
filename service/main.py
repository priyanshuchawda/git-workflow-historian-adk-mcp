"""FastAPI application exposing the historian agent via POST /ask."""

from __future__ import annotations

import asyncio
import os
from typing import Literal

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import AliasChoices, BaseModel, Field

from app.runner import ask_question

load_dotenv()

REQUEST_TIMEOUT_SECONDS = float(os.getenv("GWH_REQUEST_TIMEOUT_SECONDS", "120"))


class AskRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        description="Question for the historian agent.",
        validation_alias=AliasChoices("question", "query"),
    )
    repo_path: str | None = Field(
        default=None,
        description="Optional absolute path to the repository for this request.",
    )
    history_mode: Literal["auto", "story", "focused"] = Field(
        default="auto",
        description="How much repo-wide history context the agent should load.",
    )
    user_id: str = Field(default="api-user", description="Logical caller identifier.")
    session_id: str | None = Field(default=None, description="Optional session identifier.")


class AskResponse(BaseModel):
    answer: str
    tool_used: bool
    source: str
    tools_used: list[str]
    session_id: str | None = None


class ServiceInfo(BaseModel):
    name: str
    status: str
    ask_endpoint: str
    docs_url: str


app = FastAPI(title="AI Engineering Memory Layer (MCP-powered)", version="0.1.0")


@app.get("/", response_model=ServiceInfo)
async def root() -> ServiceInfo:
    return ServiceInfo(
        name="AI Engineering Memory Layer (MCP-powered)",
        status="ok",
        ask_endpoint="/ask",
        docs_url="/docs",
    )


@app.post("/ask", response_model=AskResponse)
async def ask_endpoint(request: AskRequest) -> AskResponse:
    try:
        result = await asyncio.wait_for(
            ask_question(
                request.question,
                repo_path=request.repo_path,
                history_mode=request.history_mode,
                user_id=request.user_id,
                session_id=request.session_id,
            ),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Historian request timed out.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    source = "MCP: Git History Tool" if result.tool_used else "LLM only (no tool calls)"
    return AskResponse(
        answer=result.answer,
        tool_used=result.tool_used,
        tools_used=result.tools_used,
        source=source,
        session_id=request.session_id,
    )


def main() -> None:
    uvicorn.run(
        "service.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
    )


if __name__ == "__main__":
    main()
