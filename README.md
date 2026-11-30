# Board Game Knowledge Agent

An AI agent designed to assit your board game sessions. Perfect for those tables where nobody actually read the rulebook, but somehow everyone's interpretation happens to favor themselves.

Rules documentation is straight from the official rulebook, but in case you're looking for strategy tips,
tier lists recommendation, or anything not covered by the manuals, the agent fills those gaps
from web searches instead.

## How it works

![How it works](docs/media/how-it-works.png)

1. A client sends `POST /ask` with a question and a `conversation_id`. API Gateway
   rejects requests that aren't signed by an authorized IAM identity.
2. The Lambda loads the conversation's history from DynamoDB and runs the agent.
3. For a rules question, the agent checks the rulebooks library and, if the game is
   there, reads its rulebook and answers from it. Otherwise it uses web search.
4. The updated conversation is saved back to DynamoDB, and the answer is returned.

### Asking for a rule

![Turn 1: Asking for a rule](docs/media/turn1.gif)

### Asking for a suggestion

![Turn 2: Asking for a suggestion](docs/media/turn2.gif)

## Agent architecture

Inspired by [Chip Huyen's](https://huyenchip.com/books/) book _AI Engineering_, I built the agent following the layer order she gives in chapter 10.

![Agent architecture](docs/media/agent-architecture.png)

> **Q: Where's the prompt caching?**
>
> **A:** _It's handled on Anthropic's server side to avoid re-processing prompts that share the same start (system_prompt, user query, tool usage data, etc.) to save costs and reduce latency_.

> **Q: And the rulebooks' cache?**
>
> **A:** _It's in memory so warm lambdas that already loaded the rules don't re-fetch them again_.

> **Q: Why not a vector DB for the rulebooks?**
>
> **A:** _Most of the rulebooks are relatively small (10-60 pages), which fit easily in Haiku's context; also, the right document is always known in advance and the questions need the whole rulebook, so loading the full Markdown is more accurate and simpler. Also, the fact that AWS hasn't approved my Bedrock model access yet might have influenced just a bit_

## Project layout

The project is meant mainly to experiment and learn AI engineering concepts, so both the structure and infrastructure were kept as simple as possible: One agent file for everything related to AI, three entry points, each having to provide their memory storage (no factory), and one routes file for the HTTP API handling.

```
app/
  agent.py           system prompt, rulebooks tools, build_agent()
  routes.py          HTTP routes: GET /health, POST /ask
  local.py           entry point: local dev server (in-memory conversations)
  lambda_handler.py  entry point: AWS Lambda (DynamoDB conversations)
  studio.py          entry point: LangGraph Studio
scripts/
  build_lambda.sh    builds the Lambda package
  upload_manual.py   converts a PDF rulebook to Markdown and uploads it to S3
terraform/           Lambda, API Gateway, DynamoDB, S3 bucket, IAM, logs
```

On the infrastructure side, no VPCs, one DynamoDB for conversation history, one S3 Bucket for the rulebooks' PDF and MD, one Lambda for the code, and the API GW with an IAM authorizer for private usage (no users intended).

## Tech stack

| Area           | Tools                                                                              |
| -------------- | ---------------------------------------------------------------------------------- |
| AI             | Claude Haiku 5.5, LangChain `create_agent`, LangGraph checkpointers, Tavily search |
| API            | Python, FastAPI                                                                    |
| Infrastructure | AWS, Terraform                                                                     |
| Tooling        | uv, LangGraph Studio, LangSmith, PyMuPDF (`pymupdf4llm`), Claude Code              |

## How to use

See [docs/how-to-use.md](docs/how-to-use.md) to connect the manuals library, use
LangGraph Studio and LangSmith, and deploy to AWS.
