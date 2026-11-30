# Board Game Knowledge Agent

An AI agent designed to assist you during long board game sessions, answering rule-related questions and clarifying
those complex situations where a bunch of rules interacts and the lack of knowledge (and some greed) makes it
impossible for the table to come to an agreement.

Rules documentation is straight from the official rulebook, but in case you're looking for strategy tips,
tier lists recommendation, or simply rules that aren't clear in the rulebook, the agent fills those gaps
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

## Tech stack

| Area           | Tools                                                                              |
| -------------- | ---------------------------------------------------------------------------------- |
| AI             | Claude Haiku 5.5, LangChain `create_agent`, LangGraph checkpointers, Tavily search |
| API            | Python, FastAPI                                                                    |
| Infrastructure | AWS, Terraform                                                                     |
| Tooling        | uv, LangGraph Studio, LangSmith, PyMuPDF (`pymupdf4llm`), Claude Code              |

## Agent architecture

Inspired by [Chip Huyen's](https://huyenchip.com/books/) book _AI Engineering_, I built the agent following the layer order she gives in chapter 10. The diagram below shows the final design - although most of the legwork is done by LangChain.

![Agent architecture](docs/media/agent-architecture.png)

> **Q: Where's the prompt caching?**
>
> **A:** _It's handled on Anthropic's server side to avoid re-processing prompts that share the same start (system_prompt, user query, data tool usage, etc.) to save costs and reduce latency_.

> **Q: And the rulebooks' cache?**
>
> **A:** _It's in memory so warm lambdas that already loaded the rules don't re-fetch them again_.

> **Q: Why not a vector DB for the rulebooks?**
>
> **A:** _Most of the rulebooks are relatively small (10-60 pages), which fit easily in Haiku's context; also, the right document is always known in advance and the questions need the whole rulebook, so loading the full Markdown is more accurate and simpler. (The truth is that AWS hasn't approved Bedrock's model access for my account yet :c)_

## Project layout

The project is meant mainly to experiment and learn AI engineering concepts, so both the structure and infrastructure were kept as simple as possible.
One agent file for everything related to AI, three entry points, each having to provide their memory storage (no factory), and one routes file for the HTTP API handling.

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

## How to use

See [docs/how-to-use.md](docs/how-to-use.md) to connect the manuals library, use
LangGraph Studio and LangSmith, and deploy to AWS.
