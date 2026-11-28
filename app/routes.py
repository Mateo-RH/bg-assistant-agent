"""HTTP routes shared by every FastAPI entry point (app/local.py, app/lambda_handler.py).

Interactive API docs are served at /docs.
"""

from fastapi import APIRouter, Request
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain_core.tracers.langchain import wait_for_all_tracers
from pydantic import BaseModel, Field

# Entry points set app.state.agent before including this router.
router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness check. Doesn't call the model or any AWS service."""
    return {"status": "ok"}


class AskRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=4000,
        description="The user's message to the agent.",
    )
    conversation_id: str = Field(
        min_length=1,
        max_length=256,
        description="Requests with the same id continue the same conversation. Chosen by the caller.",
    )


class AskResponse(BaseModel):
    answer: str = Field(description="The agent's reply (text of its final message).")


@router.post("/ask")
def ask(body: AskRequest, request: Request) -> AskResponse:
    """Send a message to the board game agent and return its reply.

    The agent may call its tools (manuals library, web search) before answering,
    so a request can take several seconds.
    """
    try:
        result = request.app.state.agent.invoke(
            {"messages": [{"role": "user", "content": body.question}]},
            config={"configurable": {"thread_id": body.conversation_id}},
        )
        return AskResponse(answer=result["messages"][-1].text)
    except ModelCallLimitExceededError:
        # The agent hit its model call limit (app/agent.py). Its partial work is already
        # checkpointed, and the conversation can continue normally.
        return AskResponse(
            answer="Sorry, I couldn't finish working out an answer to that one. "
            "Could you try asking it more specifically, or split it into smaller questions?"
        )
    finally:
        # LangSmith traces (when LANGSMITH_TRACING is on) are sent from a background
        # thread. Lambda freezes the process as soon as the response is returned, so
        # flush them now or they're delayed or lost. No-op when tracing is off.
        wait_for_all_tracers()
