from __future__ import annotations
from typing import Any, Dict, Optional, List

from neo4j import GraphDatabase
from configs.settings import settings


class Neo4jClient:
    def __init__(self):
        self._driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )

    def close(self):
        self._driver.close()

    def run_one(self, cypher: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        with self._driver.session() as session:
            res = session.run(cypher, params or {})
            rec = res.single()
            return dict(rec) if rec else None

    def run_many(self, cypher: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        with self._driver.session() as session:
            res = session.run(cypher, params or {})
            return [dict(r) for r in res]


_neo: Optional[Neo4jClient] = None


def get_neo4j() -> Neo4jClient:
    global _neo
    if _neo is None:
        _neo = Neo4jClient()
    return _neo
