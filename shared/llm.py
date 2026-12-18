from langchain_openai import ChatOpenAI
from shared.config import get_settings


def get_chat_model(temperature: float = 0.0) -> ChatOpenAI:
    settings = get_settings()
    if not settings.llm_api_key:
        raise ValueError("LLM_API_KEY is missing in .env")

    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        temperature=temperature,
    )