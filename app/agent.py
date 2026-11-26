from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic

load_dotenv()

model = ChatAnthropic(model="claude-haiku-5-5")


def ask_question(question: str) -> str:
    return model.invoke(question).text
