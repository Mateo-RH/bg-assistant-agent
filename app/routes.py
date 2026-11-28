from fastapi import APIRouter, Request
from langchain_core.tracers.langchain import wait_for_all_tracers
from pydantic import BaseModel, Field

# Entry points set app.state.agent before including this router.
router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

class AskRequest(BaseModel):
    question: str
    conversation_id: str = Field(min_length=1, max_length=256)


class AskResponse(BaseModel):
    answer: str


@router.post("/ask")
def ask(body: AskRequest, request: Request) -> AskResponse:
    try:
        result = request.app.state.agent.invoke(
            {"messages": [{"role": "user", "content": body.question}]},
            config={"configurable": {"thread_id": body.conversation_id}},
        )
        return AskResponse(answer=result["messages"][-1].text)
    finally:
        wait_for_all_tracers()
