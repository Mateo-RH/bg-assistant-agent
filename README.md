# bg-assistant-agent

A board game assistant: an LLM agent (Claude Haiku, built with LangChain/LangGraph)
that answers rules, strategy and recommendation questions. For rules it reads
official rulebooks from an S3 manuals library and cites page numbers; otherwise
it falls back to web search (Tavily). It refuses off-topic questions and
remembers each conversation.

It's served as a FastAPI app, deployed to AWS Lambda behind an IAM-authorized
API Gateway.

## Project layout

```
app/
  agent.py           system prompt, manuals tools (list_manuals, get_manual), build_agent()
  routes.py          HTTP routes: GET /health, POST /ask
  local.py           entry point: local dev server (in-memory conversations)
  lambda_handler.py  entry point: AWS Lambda (DynamoDB conversations)
  studio.py          entry point: LangGraph Studio
scripts/
  build_lambda.sh    builds the Lambda package into build/lambda/
  upload_manual.py   converts a PDF rulebook to Markdown and uploads it to S3
terraform/           Lambda, API Gateway, DynamoDB table, manuals bucket, IAM
langgraph.json       LangGraph dev server (Studio) config
```

## API

Interactive docs (OpenAPI) are at `/docs` when running locally.

- `GET /health` → `{"status": "ok"}`
- `POST /ask` with `{"question": str, "conversation_id": str (1–256 chars)}` →
  `{"answer": str}`. Reusing a `conversation_id` continues that conversation
  (see [Conversation memory](#conversation-memory)).

## Local development

The `/ask` endpoint calls Claude through the Anthropic API, and the agent's web
search tool calls Tavily. Put both keys in a git-ignored `.env` file at the repo
root, starting from the template (which also lists the optional settings below):

```sh
cp .env.example .env   # then fill in ANTHROPIC_API_KEY and TAVILY_API_KEY
```

```sh
uv run fastapi dev app/local.py
# http://127.0.0.1:8000/health
# http://127.0.0.1:8000/docs
```

### Manuals library

The agent's `list_manuals` / `get_manual` tools read rulebooks from the manuals
S3 bucket. Without `MANUALS_BUCKET` they report an empty library and the agent
falls back to web search. To use the deployed bucket locally (with `AWS_PROFILE`
set to a profile that can read it):

```sh
echo "MANUALS_BUCKET=$(cd terraform && terraform output -raw manuals_bucket)" >> .env
```

Add a manual with `scripts/upload_manual.py` (see its `--help`), for example:

```sh
uv run scripts/upload_manual.py rules.pdf --game "Root"   # uses $MANUALS_BUCKET and $AWS_PROFILE
```

The agent picks up new or re-uploaded manuals within 5 minutes, with no redeploy.
The bucket layout and `index.json` format are documented at the top of the script.

### Conversation memory

`/ask` takes a `conversation_id`; requests with the same `conversation_id`
continue the same conversation (LangGraph checkpointer):

```sh
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"conversation_id": "t1", "question": "My name is Ana."}'
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"conversation_id": "t1", "question": "What is my name?"}'
```

Each entry point supplies its own checkpointer:

- **Local (`app/local.py`):** in-process memory, lost on restart or reload.
- **Lambda (`app/lambda_handler.py`):** DynamoDB table, items expire after
  `var.conversation_ttl_days` (default 30).
- **Studio (`app/studio.py`):** none; the LangGraph dev server keeps its own threads.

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

### Tracing (LangSmith)

To record every agent run (model calls, tool calls, latency) in LangSmith, set
`LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` (optionally `LANGSMITH_PROJECT`):

- **Locally:** in `.env` (see `.env.example`).
- **On Lambda:** the key through Terraform's sensitive `langsmith_api_key`
  variable, and `LANGSMITH_TRACING` / `LANGSMITH_PROJECT` through its
  `environment` variable (see `terraform/terraform.tfvars.example`).

Tracing is off when these aren't set.

## Deploy to AWS Lambda

The app runs on Lambda via [Mangum](https://mangum.fastapiexpert.com/) (`app.lambda_handler.handler`)
behind an API Gateway HTTP API. Infrastructure lives in `terraform/`.

```sh
# 1. Build the package (Linux wheels, arm64 by default; LAMBDA_ARCH=x86_64 to change)
./scripts/build_lambda.sh

# 2. Deploy to the ka-dev account in us-east-1 (see terraform/variables.tf)
aws sso login --profile ka-dev
cd terraform
# required: the Anthropic and Tavily API keys, either in terraform.tfvars
# (git-ignored; start from terraform.tfvars.example, which also lists the
# optional overrides) or in the environment:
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
