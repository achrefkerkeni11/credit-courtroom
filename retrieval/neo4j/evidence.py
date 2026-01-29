from __future__ import annotations
from typing import Dict, Any, Optional

from retrieval.neo4j.client import get_neo4j


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _network_score(other_accounts: int, fraud_rate: float) -> float:
    """
    Continuous score in [0,1] based ONLY on the neighborhood.
    - other_accounts: how many OTHER accounts share the touchpoint (device/ip)
    - fraud_rate: fraud_tx / total_tx among those OTHER accounts
    """
    a = _clamp01(other_accounts / 50.0)   # 50+ accounts => 1.0
    f = _clamp01(fraud_rate)             # already 0..1
    # emphasize fraud_rate slightly more than size
    return _clamp01(0.6 * f + 0.4 * a)


def _risk_level(score: float) -> str:
    if score >= 0.75:
        return "HIGH"
    if score >= 0.40:
        return "MEDIUM"
    return "LOW"


def account_graph_evidence(account_id: str, limit_touchpoints: int = 5) -> Dict[str, Any]:
    """
    Graph evidence for an Account (by id), BUT decision is based on NETWORK ONLY:
    - We do NOT use applicant's own fraud/payback history.
    - We measure risk propagated by shared device/IP neighborhood.

    Returned:
    - touchpoints (distinct devices/ips used by this account)
    - best shared device stats (OTHER accounts only)
    - best shared ip stats (OTHER accounts only)
    - ring_score (continuous 0..1)
    - evidence_text (explicitly network-only)
    """
    neo = get_neo4j()
    aid = str(account_id)

    # 0) Check account exists
    q_exists = "MATCH (a:Account {id:$account_id}) RETURN a.id AS id"
    exists_row = neo.run_one(q_exists, {"account_id": aid})
    if not exists_row:
        txt = (
            "- Neo4j: Account not found in graph.\n"
            "- This is OK for new applicants: use upsert_observation() to attach an observation "
            "(device/IP/card/merchant) and then re-run evidence.\n"
            "- Network risk score: 0.00 (no neighborhood to evaluate)"
        )
        return {
            "ring_score": 0.0,
            "evidence_text": txt,
            "raw": {"account_id": aid, "found": False},
        }

    # 1) Touchpoints (what this account touches) — informational only
    q_touch = """
    MATCH (a:Account {id:$account_id})
    OPTIONAL MATCH (a)-[:MADE]->(:Transaction)-[:USED_DEVICE]->(d:Device)
    OPTIONAL MATCH (a)-[:MADE]->(:Transaction)-[:FROM_IP]->(ip:IP)
    RETURN
      count(DISTINCT d) AS device_count,
      count(DISTINCT ip) AS ip_count,
      collect(DISTINCT d.id)[0..$lim] AS devices_sample,
      collect(DISTINCT ip.value)[0..$lim] AS ips_sample
    """
    touch = neo.run_one(q_touch, {"account_id": aid, "lim": int(limit_touchpoints)}) or {}
    device_count = int(touch.get("device_count") or 0)
    ip_count = int(touch.get("ip_count") or 0)
    devices_sample = touch.get("devices_sample") or []
    ips_sample = touch.get("ips_sample") or []

    # 2) Best shared device neighborhood (OTHER accounts only)
    q_shared_device = """
    MATCH (a:Account {id:$account_id})-[:MADE]->(:Transaction)-[:USED_DEVICE]->(d:Device)
    MATCH (other:Account)-[:MADE]->(:Transaction)-[:USED_DEVICE]->(d)
    WHERE other.id <> a.id
    OPTIONAL MATCH (other)-[:MADE]->(ot:Transaction)
    WITH d, other, count(DISTINCT ot) AS other_tx
    OPTIONAL MATCH (other)-[:MADE]->(ft:Transaction {fraud_label: 1})
    WITH d, other, other_tx, count(DISTINCT ft) AS other_fraud_tx
    WITH d,
         count(DISTINCT other) AS other_accounts,
         sum(other_tx) AS other_total_tx,
         sum(other_fraud_tx) AS other_fraud_tx
    RETURN d.id AS device_id,
           other_accounts,
           other_total_tx,
           other_fraud_tx,
           CASE WHEN other_total_tx = 0 THEN 0.0 ELSE (toFloat(other_fraud_tx)/toFloat(other_total_tx)) END AS fraud_rate
    ORDER BY fraud_rate DESC, other_accounts DESC
    LIMIT 1
    """
    best_dev = neo.run_one(q_shared_device, {"account_id": aid})

    # 3) Best shared IP neighborhood (OTHER accounts only)
    q_shared_ip = """
    MATCH (a:Account {id:$account_id})-[:MADE]->(:Transaction)-[:FROM_IP]->(ip:IP)
    MATCH (other:Account)-[:MADE]->(:Transaction)-[:FROM_IP]->(ip)
    WHERE other.id <> a.id
    OPTIONAL MATCH (other)-[:MADE]->(ot:Transaction)
    WITH ip, other, count(DISTINCT ot) AS other_tx
    OPTIONAL MATCH (other)-[:MADE]->(ft:Transaction {fraud_label: 1})
    WITH ip, other, other_tx, count(DISTINCT ft) AS other_fraud_tx
    WITH ip,
         count(DISTINCT other) AS other_accounts,
         sum(other_tx) AS other_total_tx,
         sum(other_fraud_tx) AS other_fraud_tx
    RETURN ip.value AS ip_value,
           other_accounts,
           other_total_tx,
           other_fraud_tx,
           CASE WHEN other_total_tx = 0 THEN 0.0 ELSE (toFloat(other_fraud_tx)/toFloat(other_total_tx)) END AS fraud_rate
    ORDER BY fraud_rate DESC, other_accounts DESC
    LIMIT 1
    """
    best_ip = neo.run_one(q_shared_ip, {"account_id": aid})

    # 4) Continuous ring_score = max(device_score, ip_score)
    dev_score = 0.0
    ip_score = 0.0

    if best_dev:
        dev_score = _network_score(
            int(best_dev.get("other_accounts") or 0),
            float(best_dev.get("fraud_rate") or 0.0),
        )
    if best_ip:
        ip_score = _network_score(
            int(best_ip.get("other_accounts") or 0),
            float(best_ip.get("fraud_rate") or 0.0),
        )

    ring_score = float(max(dev_score, ip_score))
    level = _risk_level(ring_score)

    # Evidence text (network-only explanation)
    lines = []
    lines.append("- Neo4j principle: applicant is treated as NEUTRAL; we judge ONLY the NETWORK neighborhood.")
    lines.append(f"- Touchpoints (informational): distinct_devices={device_count}, distinct_ips={ip_count}")
    if devices_sample:
        lines.append(f"- Devices sample: {devices_sample}")
    if ips_sample:
        lines.append(f"- IPs sample: {ips_sample}")

    if best_dev:
        lines.append(
            f"- Network via Device: device={best_dev.get('device_id')} "
            f"other_accounts={best_dev.get('other_accounts')} "
            f"other_tx={best_dev.get('other_total_tx')} "
            f"other_fraud_tx={best_dev.get('other_fraud_tx')} "
            f"fraud_rate≈{float(best_dev.get('fraud_rate') or 0.0):.2f} "
            f"device_score≈{dev_score:.2f}"
        )
    else:
        lines.append("- Network via Device: none (no shared device neighborhood)")

    if best_ip:
        lines.append(
            f"- Network via IP: ip={best_ip.get('ip_value')} "
            f"other_accounts={best_ip.get('other_accounts')} "
            f"other_tx={best_ip.get('other_total_tx')} "
            f"other_fraud_tx={best_ip.get('other_fraud_tx')} "
            f"fraud_rate≈{float(best_ip.get('fraud_rate') or 0.0):.2f} "
            f"ip_score≈{ip_score:.2f}"
        )
    else:
        lines.append("- Network via IP: none (no shared IP neighborhood)")

    lines.append(f"- Network risk score (ring_score): {ring_score:.2f} (level={level}, 0=no signal, 1=strong)")

    return {
        "ring_score": ring_score,
        "evidence_text": "\n".join(lines),
        "raw": {
            "account_id": aid,
            "found": True,
            "device_count": device_count,
            "ip_count": ip_count,
            "devices_sample": devices_sample,
            "ips_sample": ips_sample,
            "best_dev": best_dev,
            "best_ip": best_ip,
            "device_score": dev_score,
            "ip_score": ip_score,
            "risk_level": level,
        },
    }


# Backward compatible alias
def get_account_evidence(account_id: str) -> Dict[str, Any]:
    return account_graph_evidence(account_id)
