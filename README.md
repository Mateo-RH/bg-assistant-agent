# bg-agent

FastAPI service.

## Local development

The `/ask` endpoint calls Claude through the Anthropic API. Put your key in a
git-ignored `.env` file at the repo root:

```sh
echo 'ANTHROPIC_API_KEY=sk-ant-...' > .env
```

```sh
uv run fastapi dev app/main.py
# http://127.0.0.1:8000/health
```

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
# required: the Anthropic API key, via terraform.tfvars or the environment
export TF_VAR_anthropic_api_key=sk-ant-...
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
