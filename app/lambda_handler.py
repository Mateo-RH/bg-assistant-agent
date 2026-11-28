"""AWS Lambda entry point (handler: app.lambda_handler.handler).

Conversations are stored in DynamoDB. All settings come from the Lambda's
environment variables, set by Terraform (terraform/main.tf).
"""

import os

from fastapi import FastAPI
from langgraph_checkpoint_aws import DynamoDBSaver
from mangum import Mangum

from app.agent import build_agent
from app.routes import router

checkpointer = DynamoDBSaver(
    table_name=os.environ["CONVERSATION_TABLE"],
    # Set from var.conversation_ttl_days.
    ttl_seconds=60 * 60 * 24 * int(os.getenv("CONVERSATION_TTL_DAYS", "30")),
    # Consecutive turns of a conversation can land on different Lambda instances;
    # strongly consistent reads guarantee each sees the previous checkpoint.
    consistent_read=True,
)

app = FastAPI(title="bg-assistant-agent")
# Built at import time (Lambda's init phase), so warm invocations reuse the model
# and boto3 clients.
app.state.agent = build_agent(checkpointer)
app.include_router(router)

handler = Mangum(app, lifespan="off")
