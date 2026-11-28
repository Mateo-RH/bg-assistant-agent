"""Entry point for LangGraph Studio (`langgraph dev`, see langgraph.json).

The dev server handles threads and persistence itself, so the graph has no checkpointer.
"""

from app.agent import build_agent

graph = build_agent()
