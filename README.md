# bg-agent

FastAPI service.

## Local development

The `/ask` endpoint calls Claude through the Anthropic API, and the agent's web
search tool calls Tavily. Put both keys in a git-ignored `.env` file at the repo root:

```sh
cat > .env <<'EOF'
ANTHROPIC_API_KEY=sk-ant-...
TAVILY_API_KEY=tvly-...
EOF
```

```sh
uv run fastapi dev app/main.py
# http://127.0.0.1:8000/health
```

### Manuals library

The agent's `list_manuals` / `get_manual` tools read rulebooks from the manuals
S3 bucket. Without `MANUALS_BUCKET` they report an empty library and the agent
falls back to web search. To use the deployed bucket locally (with `AWS_PROFILE`
set to a profile that can read it):

```sh
echo "MANUALS_BUCKET=$(cd terraform && terraform output -raw manuals_bucket)" >> .env
```

Add a manual with `scripts/upload_manual.py` (see its `--help`).

### Conversation memory

`/ask` takes a `conversation_id`; requests with the same `conversation_id`
continue the same conversation (LangGraph checkpointer):

```sh
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"conversation_id": "t1", "question": "My name is Ana."}'
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"conversation_id": "t1", "question": "What is my name?"}'
```

The checkpointer is chosen by environment:

- **`CONVERSATION_TABLE` unset (default locally):** in-process memory, lost on
  restart or reload.
- **`CONVERSATION_TABLE` set (always on Lambda):** DynamoDB table, items expire
  after 30 days.

To exercise the DynamoDB path locally, run DynamoDB Local (port 8001 so it
doesn't clash with the API) and add the variables to `.env`:

```sh
docker run -d --name dynamodb-local -p 8001:8000 amazon/dynamodb-local
AWS_ACCESS_KEY_ID=local AWS_SECRET_ACCESS_KEY=local AWS_REGION=us-east-1 \
aws dynamodb create-table --endpoint-url http://localhost:8001 \
  --table-name conversations \
  --attribute-definitions AttributeName=PK,AttributeType=S AttributeName=SK,AttributeType=S \
  --key-schema AttributeName=PK,KeyType=HASH AttributeName=SK,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST

cat >> .env <<'EOF'
CONVERSATION_TABLE=conversations
DYNAMODB_ENDPOINT_URL=http://localhost:8001
AWS_ACCESS_KEY_ID=local
AWS_SECRET_ACCESS_KEY=local
AWS_REGION=us-east-1
EOF
```

Remove those lines from `.env` to go back to in-memory.

### LangGraph Studio

To chat with the agent and inspect each step (model calls, tool calls, state)
in [LangGraph Studio](https://docs.langchain.com/langsmith/studio):

```sh
uv run langgraph dev
```

This starts a local server on port 2024 (configured in `langgraph.json`, reading
`.env`) and opens Studio at
`https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024`. Safari
blocks the connection to localhost; use Chrome, or run with `--tunnel`.

Studio loads `app/studio.py`, which is the same agent without a checkpointer:
the dev server keeps its own threads in `.langgraph_api/`. Code changes reload
automatically.

## Deploy to AWS Lambda

The app runs on Lambda via [Mangum](https://mangum.fastapiexpert.com/) (`app.main.handler`)
behind an API Gateway HTTP API. Infrastructure lives in `terraform/`.

```sh
# 1. Build the package (Linux wheels, arm64 by default; LAMBDA_ARCH=x86_64 to change)
./scripts/build_lambda.sh

# 2. Deploy to the ka-dev account in us-east-1 (see terraform/variables.tf)
aws sso login --profile ka-dev
cd terraform
# optional: override defaults from variables.tf in terraform.tfvars (git-ignored)
# required: the Anthropic and Tavily API keys, via terraform.tfvars or the environment
export TF_VAR_anthropic_api_key=sk-ant-...
export TF_VAR_tavily_api_key=tvly-...
terraform init
terraform apply

# 3. Test (requests must be signed with your AWS credentials; plain curl gets 403)
eval "$(aws configure export-credentials --profile ka-dev --format env)"
#    (the signing region must match var.aws_region)
curl --aws-sigv4 "aws:amz:us-east-1:execute-api" \
  --user "$AWS_ACCESS_KEY_ID:$AWS_SECRET_ACCESS_KEY" \
  -H "x-amz-security-token: $AWS_SESSION_TOKEN" \
  "$(terraform output -raw api_url)health"
```

The API uses IAM authorization: only IAM identities in the account with
`execute-api:Invoke` permission can call it.

Re-run step 1 before `terraform apply` whenever the code or dependencies change.
