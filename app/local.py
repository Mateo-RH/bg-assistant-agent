"""Local entry point: `uv run fastapi dev app/local.py`.

Reads settings and API keys from .env at the repo root. Conversations are kept
in process memory and lost on restart / reload.
"""

from dotenv import load_dotenv
from fastapi import FastAPI
from langgraph.checkpoint.memory import InMemorySaver

from app.agent import build_agent
from app.routes import router

# Before build_agent(), which reads the API keys.
load_dotenv()

app = FastAPI(title="bg-assistant-agent")
app.state.agent = build_agent(InMemorySaver())
app.include_router(router)
