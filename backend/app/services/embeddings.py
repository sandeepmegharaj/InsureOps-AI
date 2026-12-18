import math
from langchain_openai import OpenAIEmbeddings


def validate_vectors(vectors, count):
    if len(vectors) != count or any(len(v) != 1536 or not all(math.isfinite(x) for x in v) for v in vectors):
        raise ValueError('Expected one finite 1536-dimensional embedding per input')
    return vectors


class Embeddings:
    def __init__(self, key, base_url='', model='text-embedding-3-small'):
        self.client = OpenAIEmbeddings(model=model, dimensions=1536,
                                      api_key=key, base_url=base_url or None,
                                      check_embedding_ctx_length=False,
                                      request_timeout=60, max_retries=2)

    async def documents(self, texts):
        return validate_vectors(await self.client.aembed_documents(texts), len(texts))

    async def query(self, text):
        return validate_vectors([await self.client.aembed_query(text)], 1)[0]
