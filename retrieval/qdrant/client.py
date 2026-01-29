# retrieval/qdrant/client.py
import os
from functools import lru_cache
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.http import models as rest

from configs.settings import settings


@lru_cache(maxsize=1)
def get_qdrant() -> QdrantClient:
    """
    Returns a cached QdrantClient.
    Works with local docker qdrant (http://localhost:6333)
    """
    url = getattr(settings, "QDRANT_URL", None) or os.getenv("QDRANT_URL", "http://localhost:6333")
    api_key = getattr(settings, "QDRANT_API_KEY", None) or os.getenv("QDRANT_API_KEY", None)

    if api_key:
        return QdrantClient(url=url, api_key=api_key)
    return QdrantClient(url=url)


def get_collection() -> str:
    """
    Collection name where applicants are stored.
    """
    return getattr(settings, "QDRANT_COLLECTION", None) or os.getenv("QDRANT_COLLECTION", "applicants_v1")


def ensure_collection(
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
    vector_size: Optional[int] = None,
    distance: rest.Distance = rest.Distance.COSINE,
) -> str:
    """
    Ensure that the Qdrant collection exists.
    Creates it if missing.
    """
    client = client or get_qdrant()
    name = collection_name or get_collection()
    vsize = int(vector_size or settings.QDRANT_VECTOR_SIZE)

    if not client.collection_exists(collection_name=name):
        client.create_collection(
            collection_name=name,
            vectors_config=rest.VectorParams(
                size=vsize,
                distance=distance
            ),
        )

    return name
