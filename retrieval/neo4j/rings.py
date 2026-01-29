from retrieval.neo4j.client import get_neo4j


def top_suspicious_rings(limit: int = 20):
    neo = get_neo4j()
    q = """
    MATCH (a:Account)-[:MADE]->(:Transaction)-[:USED_DEVICE]->(d:Device)
    MATCH (a)-[:MADE]->(:Transaction)-[:FROM_IP]->(ip:IP)
    WITH d, ip, collect(DISTINCT a.id) AS accounts
    WITH d, ip, accounts, size(accounts) AS ring_size
    WHERE ring_size >= 3
    RETURN d.id AS device_id, ip.value AS ip_value, ring_size, accounts
    ORDER BY ring_size DESC
    LIMIT $limit
    """
    return neo.run_many(q, {"limit": int(limit)})
