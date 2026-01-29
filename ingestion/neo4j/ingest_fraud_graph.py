import pandas as pd
from pathlib import Path
from neo4j import GraphDatabase
from configs.settings import settings

# repo root = 2 levels up from this file (ingestion/neo4j/...)
REPO_ROOT = Path(__file__).resolve().parents[2]
EXCEL_PATH = REPO_ROOT / "credit_card_fraud_graph_ready.xlsx"

SHEET_NAME = 0
BATCH_SIZE = 2000

COLMAP = {
    "customer_id": "customer_id",
    "account_id": "account_id",
    "card_id": "card_id",
    "device_id": "device_id",
    "device_type": "device_type",
    "ip_value": "ip_address_graph",
    "ip_asn": "ip_asn",
    "merchant_id": "merchant_id",
    "merchant_name": "merchant_name",
    "mcc_group": "mcc_group",
    "mcc": "mcc",
    "tx_id": "Transaction ID",
    "tx_datetime": "transaction_datetime",
    "amount": "transaction_amount",
    "currency": "currency",
    "fraud_label": "fraud_label",
    "ring_id": "ring_id",
    "ring_member_flag": "ring_member_flag",
    "graph_link_reason": "graph_link_reason",
}

REQUIRED_EXCEL_COLS = [
    COLMAP["customer_id"],
    COLMAP["card_id"],
    COLMAP["device_id"],
    COLMAP["ip_value"],
    COLMAP["merchant_id"],
    COLMAP["merchant_name"],
    COLMAP["mcc_group"],
    COLMAP["tx_id"],
    COLMAP["tx_datetime"],
    COLMAP["amount"],
    COLMAP["currency"],
    COLMAP["fraud_label"],
]

CYPHER_BATCH = """
UNWIND $rows AS r

MERGE (a:Account {id: r.customer_id})
MERGE (c:Card {id: r.card_id})
MERGE (d:Device {id: r.device_id})
  ON CREATE SET d.type = r.device_type

MERGE (ip:IP {value: r.ip_value})
  ON CREATE SET ip.asn = r.ip_asn

MERGE (m:Merchant {id: r.merchant_id})
SET
  m.name = r.merchant_name,
  m.mcc_group = r.mcc_group,
  m.mcc = r.mcc

MERGE (t:Transaction {id: r.tx_id})
SET
  t.datetime = r.tx_datetime,
  t.amount = r.amount,
  t.currency = r.currency,
  t.fraud_label = r.fraud_label,
  t.ring_id = r.ring_id,
  t.ring_member_flag = r.ring_member_flag,
  t.graph_link_reason = r.graph_link_reason

MERGE (a)-[:OWNS_CARD]->(c)
MERGE (a)-[:MADE]->(t)
MERGE (t)-[:USED_CARD]->(c)
MERGE (t)-[:USED_DEVICE]->(d)
MERGE (t)-[:FROM_IP]->(ip)
MERGE (t)-[:AT_MERCHANT]->(m)
"""

def chunker(df: pd.DataFrame, size: int):
    for i in range(0, len(df), size):
        yield df.iloc[i:i + size]

def assert_required_cols(df: pd.DataFrame):
    missing = [c for c in REQUIRED_EXCEL_COLS if c not in df.columns]
    if missing:
        raise ValueError(
            f"Colonnes manquantes dans l'Excel: {missing}\n\n"
            f"Colonnes trouvées:\n{df.columns.tolist()}"
        )

def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    dt_col = COLMAP["tx_datetime"]
    if dt_col in df.columns:
        df[dt_col] = pd.to_datetime(df[dt_col], errors="coerce").dt.strftime("%Y-%m-%dT%H:%M:%S")

    amt_col = COLMAP["amount"]
    if amt_col in df.columns:
        df[amt_col] = pd.to_numeric(df[amt_col], errors="coerce")

    fl_col = COLMAP["fraud_label"]
    if fl_col in df.columns:
        df[fl_col] = df[fl_col].fillna(0).astype(int)

    if COLMAP["ring_member_flag"] in df.columns:
        df[COLMAP["ring_member_flag"]] = pd.to_numeric(
            df[COLMAP["ring_member_flag"]], errors="coerce"
        ).fillna(0).astype(int)

    df = df.where(pd.notnull(df), None)
    return df

def build_rows(df: pd.DataFrame) -> list[dict]:
    rows = []
    for _, r in df.iterrows():
        rows.append({
            "customer_id": r.get(COLMAP["customer_id"]),
            "card_id": r.get(COLMAP["card_id"]),
            "device_id": r.get(COLMAP["device_id"]),
            "device_type": r.get(COLMAP["device_type"]),
            "ip_value": r.get(COLMAP["ip_value"]),
            "ip_asn": r.get(COLMAP["ip_asn"]),
            "merchant_id": r.get(COLMAP["merchant_id"]),
            "merchant_name": r.get(COLMAP["merchant_name"]),
            "mcc_group": r.get(COLMAP["mcc_group"]),
            "mcc": r.get(COLMAP["mcc"]),
            "tx_id": r.get(COLMAP["tx_id"]),
            "tx_datetime": r.get(COLMAP["tx_datetime"]),
            "amount": r.get(COLMAP["amount"]),
            "currency": r.get(COLMAP["currency"]),
            "fraud_label": r.get(COLMAP["fraud_label"]),
            "ring_id": r.get(COLMAP["ring_id"]),
            "ring_member_flag": r.get(COLMAP["ring_member_flag"]),
            "graph_link_reason": r.get(COLMAP["graph_link_reason"]),
        })
    return rows

def main():
    print("[INFO] Reading Excel:", EXCEL_PATH)
    df = pd.read_excel(EXCEL_PATH, sheet_name=SHEET_NAME)

    assert_required_cols(df)
    df = normalize_df(df)

    print("[INFO] Connecting to Neo4j:", settings.NEO4J_URI)
    driver = GraphDatabase.driver(
        settings.NEO4J_URI,
        auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
    )

    total = 0
    with driver.session() as session:
        for part in chunker(df, BATCH_SIZE):
            rows = build_rows(part)
            session.run(CYPHER_BATCH, {"rows": rows})
            total += len(rows)
            print(f"[OK] Ingested rows: {total}")

    driver.close()
    print("[DONE] Ingestion complete.")

if __name__ == "__main__":
    main()
