from dotenv import load_dotenv
from langchain_aws import ChatBedrockConverse

load_dotenv()

model = ChatBedrockConverse(model="us.anthropic.claude-haiku-5-5")


def ask_question(question: str) -> str:
    return model.invoke(question).text
