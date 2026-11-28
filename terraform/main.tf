locals {
  build_dir = "${path.module}/../build/lambda"

  # Only set LANGSMITH_API_KEY when a key is given (tracing stays off otherwise).
  langsmith_env = var.langsmith_api_key == null ? {} : { LANGSMITH_API_KEY = var.langsmith_api_key }
}

data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = local.build_dir
  output_path = "${path.module}/../build/lambda.zip"
}

# --- IAM --------------------------------------------------------------------

data "aws_iam_policy_document" "assume_lambda" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda" {
  name               = "${var.project_name}-lambda"
  assume_role_policy = data.aws_iam_policy_document.assume_lambda.json
}

resource "aws_iam_role_policy_attachment" "basic_execution" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# --- Conversation memory (LangGraph DynamoDBSaver) --------------------------

# Key schema and TTL attribute are fixed by langgraph-checkpoint-aws.
resource "aws_dynamodb_table" "conversations" {
  name         = "${var.project_name}-conversations"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "PK"
  range_key    = "SK"

  attribute {
    name = "PK"
    type = "S"
  }

  attribute {
    name = "SK"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }
}

data "aws_iam_policy_document" "conversations" {
  statement {
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:Query",
      "dynamodb:BatchGetItem",
      "dynamodb:BatchWriteItem",
    ]
    resources = [aws_dynamodb_table.conversations.arn]
  }
}

resource "aws_iam_role_policy" "conversations" {
  name   = "conversations-dynamodb"
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.conversations.json
}

# --- Manuals -----------------------------------------------------------------

data "aws_caller_identity" "current" {}

# Written by scripts/upload_manual.py: manuals/index.json, manuals/<slug>.md, manuals/<slug>.pdf.
resource "aws_s3_bucket" "manuals" {
  # Bucket names are global, so the account ID keeps this one unique.
  bucket = "${var.project_name}-manuals-${data.aws_caller_identity.current.account_id}"
}

# New buckets already block public access by default; this makes it explicit
# and stops it from being turned off by accident.
resource "aws_s3_bucket_public_access_block" "manuals" {
  bucket                  = aws_s3_bucket.manuals.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# The agent's list_manuals / get_manual tools only read the index and Markdown files.
# The "manuals/" prefix must match app/agent.py and scripts/upload_manual.py.
data "aws_iam_policy_document" "manuals" {
  statement {
    actions = ["s3:GetObject"]
    resources = [
      "${aws_s3_bucket.manuals.arn}/manuals/index.json",
      "${aws_s3_bucket.manuals.arn}/manuals/*.md",
    ]
  }
  # Without ListBucket, a missing index.json returns AccessDenied instead of NoSuchKey.
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.manuals.arn]
  }
}

resource "aws_iam_role_policy" "manuals" {
  name   = "manuals-s3-read"
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.manuals.json
}

# --- Logs -------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.project_name}"
  retention_in_days = var.log_retention_days
}

# --- Lambda -----------------------------------------------------------------

resource "aws_lambda_function" "api" {
  function_name    = var.project_name
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.11"
  handler          = "app.lambda_handler.handler"
  architectures    = [var.architecture]
  memory_size      = var.memory_size
  timeout          = var.timeout
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256

  environment {
    variables = merge(var.environment, local.langsmith_env, {
      ANTHROPIC_API_KEY     = var.anthropic_api_key
      TAVILY_API_KEY        = var.tavily_api_key
      CONVERSATION_TABLE    = aws_dynamodb_table.conversations.name
      CONVERSATION_TTL_DAYS = tostring(var.conversation_ttl_days)
      MANUALS_BUCKET        = aws_s3_bucket.manuals.bucket
    })
  }

  depends_on = [
    aws_iam_role_policy_attachment.basic_execution,
    aws_iam_role_policy.conversations,
    aws_iam_role_policy.manuals,
    aws_cloudwatch_log_group.lambda,
  ]
}

# --- HTTP API (API Gateway v2) ---------------------------------------------

resource "aws_apigatewayv2_api" "http" {
  name          = var.project_name
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.http.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
}

# Every request must be SigV4-signed by an IAM identity with execute-api:Invoke;
# unsigned requests are rejected with 403 before reaching the Lambda.
resource "aws_apigatewayv2_route" "default" {
  api_id             = aws_apigatewayv2_api.http.id
  route_key          = "$default"
  target             = "integrations/${aws_apigatewayv2_integration.lambda.id}"
  authorization_type = "AWS_IAM"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http.execution_arn}/*/*"
}
