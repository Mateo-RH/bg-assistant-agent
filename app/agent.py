import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic
from langchain_tavily import TavilySearch
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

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
        ttl_seconds=60 * 60 * 24 * 30, # 30 days
        # Consecutive turns of a conversation can land on different Lambda instances;
        # strongly consistent reads guarantee each sees the previous checkpoint.
        consistent_read=True,
    )

# Built at import time so warm Lambda invocations reuse the model and boto3 clients.
# TavilySearch reads TAVILY_API_KEY and fails here (at cold start) if it's missing.
agent = create_agent(
    model=ChatAnthropic(model="claude-haiku-5-5"),
    checkpointer=_make_checkpointer(),
    # "basic" depth keeps search latency low: API Gateway cuts requests off at 30s.
    tools=[TavilySearch(max_results=5, search_depth="basic")],
)


def ask_question(question: str, conversation_id: str) -> str:
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": conversation_id}},
    )
    return result["messages"][-1].text
