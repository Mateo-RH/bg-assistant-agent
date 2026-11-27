variable "aws_region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-1"
}

variable "aws_profile" {
  description = "AWS CLI profile (from ~/.aws/config) used to deploy."
  type        = string
  default     = "ka-dev"
}

variable "project_name" {
  description = "Name used for the Lambda function and related resources."
  type        = string
  default     = "bg-agent"
}

variable "architecture" {
  description = "Lambda CPU architecture. Must match LAMBDA_ARCH used by scripts/build_lambda.sh."
  type        = string
  default     = "arm64"

  validation {
    condition     = contains(["arm64", "x86_64"], var.architecture)
    error_message = "architecture must be arm64 or x86_64."
  }
}

variable "memory_size" {
  description = "Lambda memory in MB."
  type        = number
  default     = 512
}

variable "timeout" {
  description = "Lambda timeout in seconds."
  type        = number
  default     = 30
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days."
  type        = number
  default     = 14
}

variable "conversation_ttl_days" {
  description = "Days before a conversation expires in DynamoDB."
  type        = number
  default     = 30
}

variable "environment" {
  description = "Environment variables passed to the Lambda function."
  type        = map(string)
  default     = {}
}

variable "anthropic_api_key" {
  description = "Anthropic API key, exposed to the Lambda as ANTHROPIC_API_KEY. Set it in terraform.tfvars or via TF_VAR_anthropic_api_key."
  type        = string
  sensitive   = true
}

variable "tavily_api_key" {
  description = "Tavily API key for the web search tool, exposed to the Lambda as TAVILY_API_KEY. Set it in terraform.tfvars or via TF_VAR_tavily_api_key."
  type        = string
  sensitive   = true
}
