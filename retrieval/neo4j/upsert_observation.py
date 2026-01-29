from __future__ import annotations
from typing import Optional, Dict, Any
from datetime import datetime, timezone

from neo4j import GraphDatabase
from configs.settings import settings


def upsert_observation(
    account_id: str,
    device_id: Optional[str] = None,
    device_type: Optional[str] = None,
    ip_value: Optional[str] = None,
    ip_asn: Optional[str] = None,
    card_id: Optional[str] = None,
    merchant_id: Optional[str] = None,
    merchant_name: Optional[str] = None,
    mcc_group: Optional[str] = None,
    mcc: Optional[str] = None,
    amount: Optional[float] = None,
    currency: str = "TND",
) -> Dict[str, Any]:
    """
    Create/Update a NEUTRAL observation in the graph:
    - MERGE Account(id=account_id) with a.is_observation=true
    - MERGE Transaction(id="OBS_<account_id>") with t.is_observation=true
    - Connect transaction to provided device/ip/card/merchant

    This is the correct way to demo network-risk for a NEW applicant
    without relying on "does this account already exist historically".
    """
    aid = str(account_id)
    tx_id = f"OBS_{aid}"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    cypher = """
    MERGE (a:Account {id:$account_id})
    SET a.is_observation = true

    MERGE (t:Transaction {id:$tx_id})
    SET t.is_observation = true,
        t.datetime = $datetime,
        t.amount = $amount,
        t.currency = $currency

    MERGE (a)-[:MADE]->(t)

    // Optional Device
    FOREACH (_ IN CASE WHEN $device_id IS NULL THEN [] ELSE [1] END |
      MERGE (d:Device {id:$device_id})
      SET d.type = coalesce($device_type, d.type)
      MERGE (t)-[:USED_DEVICE]->(d)
    )

    // Optional IP
    FOREACH (_ IN CASE WHEN $ip_value IS NULL THEN [] ELSE [1] END |
      MERGE (ip:IP {value:$ip_value})
      SET ip.asn = coalesce($ip_asn, ip.asn)
      MERGE (t)-[:FROM_IP]->(ip)
    )

    // Optional Card
    FOREACH (_ IN CASE WHEN $card_id IS NULL THEN [] ELSE [1] END |
      MERGE (c:Card {id:$card_id})
      MERGE (a)-[:OWNS_CARD]->(c)
      MERGE (t)-[:USED_CARD]->(c)
    )

    // Optional Merchant
    FOREACH (_ IN CASE WHEN $merchant_id IS NULL THEN [] ELSE [1] END |
      MERGE (m:Merchant {id:$merchant_id})
      SET m.name = coalesce($merchant_name, m.name),
          m.mcc_group = coalesce($mcc_group, m.mcc_group),
          m.mcc = coalesce($mcc, m.mcc)
      MERGE (t)-[:AT_MERCHANT]->(m)
    )

    RETURN a.id AS account_id, t.id AS tx_id
    """

    params = {
        "account_id": aid,
        "tx_id": tx_id,
        "datetime": now_iso,
        "amount": float(amount) if amount is not None else None,
        "currency": currency,

        "device_id": device_id,
        "device_type": device_type,

        "ip_value": ip_value,
        "ip_asn": ip_asn,

        "card_id": card_id,

        "merchant_id": merchant_id,
        "merchant_name": merchant_name,
        "mcc_group": mcc_group,
        "mcc": mcc,
    }

    driver = GraphDatabase.driver(settings.NEO4J_URI, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD))
    try:
        with driver.session() as session:
            rec = session.run(cypher, params).single()
            if not rec:
                return {"ok": False, "account_id": aid, "tx_id": tx_id}
            return {"ok": True, "account_id": rec["account_id"], "tx_id": rec["tx_id"]}
    finally:
        driver.close()
