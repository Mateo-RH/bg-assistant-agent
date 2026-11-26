output "api_url" {
  description = "Base URL of the deployed API."
  value       = aws_apigatewayv2_stage.default.invoke_url
}

output "conversation_table" {
  description = "DynamoDB table holding conversation memory."
  value       = aws_dynamodb_table.conversations.name
}

output "function_name" {
  description = "Lambda function name."
  value       = aws_lambda_function.api.function_name
}
