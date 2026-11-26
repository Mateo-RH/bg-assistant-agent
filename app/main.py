from fastapi import FastAPI
from mangum import Mangum
from pydantic import BaseModel, Field

from app.agent import ask_question

app = FastAPI(title="bg-agent")


class AskRequest(BaseModel):
    question: str
    conversation_id: str = Field(min_length=1, max_length=256)


class AskResponse(BaseModel):
    answer: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask")
def ask(body: AskRequest) -> AskResponse:
    return AskResponse(answer=ask_question(body.question, body.conversation_id))


# AWS Lambda entrypoint (handler: app.main.handler)
handler = Mangum(app, lifespan="off")
