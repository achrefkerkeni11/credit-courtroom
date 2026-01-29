from retrieval.neo4j.evidence import account_graph_evidence


def build_context(case: dict, qdrant_hits: list) -> dict:
    # in your graph: Account.id == customer_id (string)
    cid = str(case["customer_id"])
    graph = account_graph_evidence(cid)

    return {
        "case": case,
        "qdrant_hits": qdrant_hits,
        "graph_evidence": graph["evidence_text"],
        "ring_score": graph["ring_score"],
    }
