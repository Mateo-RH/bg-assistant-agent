"""LangGraph Studio entry point (`uv run langgraph dev`, see langgraph.json).

The dev server loads .env itself (langgraph.json "env") and handles threads and
persistence, so the graph has no checkpointer.
"""

from app.agent import build_agent

graph = build_agent()
