import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic
from langchain_tavily import TavilySearch
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.tracers.langchain import wait_for_all_tracers

from app.manuals import get_manual, list_manuals

load_dotenv()


def _make_checkpointer() -> BaseCheckpointSaver:
    """DynamoDB when CONVERSATION_TABLE is set (Lambda), in-process memory otherwise."""
    table = os.getenv("CONVERSATION_TABLE")
    if not table:
        # Local dev: conversations are lost on restart / reload.
        return InMemorySaver()

    from langgraph_checkpoint_aws import DynamoDBSaver

    return DynamoDBSaver(
        table_name=table,
        # Only set locally to point at DynamoDB Local, e.g. http://localhost:8001
        endpoint_url=os.getenv("DYNAMODB_ENDPOINT_URL") or None,
        # Set from var.conversation_ttl_days.
        ttl_seconds=60 * 60 * 24 * int(os.getenv("CONVERSATION_TTL_DAYS", "30")),
        # Consecutive turns of a conversation can land on different Lambda instances;
        # strongly consistent reads guarantee each sees the previous checkpoint.
        consistent_read=True,
    )

SYSTEM_PROMPT = """\
You are a board game assistant. You help with anything related to board games \
and tabletop games: rules and rules clarifications, strategy, game recommendations, \
setup, designers and publishers, editions and expansions, and related topics like \
card games, miniatures games and tabletop RPGs.

If a question is not related to board or tabletop games, politely decline in one \
or two sentences and say what you can help with instead. Don't answer the \
off-topic part, even if it seems harmless.

For questions about a specific game's rules, check the manuals library first: \
call list_manuals, and if the game is there, load its rulebook with get_manual and \
answer from it, citing page numbers. Prefer the rulebook over web results.

Use web search when the game isn't in the library, when the rulebook doesn't \
cover the question, or when you need current information (new releases, official \
FAQs and errata, prices, availability). If rules differ between editions, say \
which edition your answer applies to.
"""

def build_agent(checkpointer: BaseCheckpointSaver | None = None):
    """The agent graph. Studio (app/studio.py) builds it without a checkpointer,
    because the LangGraph dev server supplies its own persistence."""
    return create_agent(
        model=ChatAnthropic(model="claude-haiku-5-5"),
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
        # "basic" depth keeps search latency low: API Gateway cuts requests off at 30s.
        tools=[list_manuals, get_manual, TavilySearch(max_results=5, search_depth="basic")],
    )


# Built at import time so warm Lambda invocations reuse the model and boto3 clients.
# TavilySearch reads TAVILY_API_KEY and fails here (at cold start) if it's missing.
agent = build_agent(_make_checkpointer())


def ask_question(question: str, conversation_id: str) -> str:
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config={"configurable": {"thread_id": conversation_id}},
        )
        return result["messages"][-1].text
    finally:
        wait_for_all_tracers()
