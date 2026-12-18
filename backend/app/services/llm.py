from langchain_openai import ChatOpenAI


def create_chat_model(settings):
    if settings.chat_provider == 'groq':
        return ChatOpenAI(model=settings.groq_chat_model, api_key=settings.groq_api_key,
                          base_url='https://api.groq.com/openai/v1',
                          temperature=0, timeout=45, max_retries=1,
                          reasoning_effort='low')
    return ChatOpenAI(model=settings.chat_model, api_key=settings.openai_api_key,
                      base_url=settings.openai_base_url or None,
                      temperature=0, timeout=45, max_retries=1)
