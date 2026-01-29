import os
import asyncio
from dotenv import load_dotenv

load_dotenv()

print("GROQ_API_KEY loaded:", bool(os.getenv("GROQ_API_KEY")))
print("NEO4J_URI loaded:", bool(os.getenv("NEO4J_URI")))
print("QDRANT_URL loaded:", bool(os.getenv("QDRANT_URL")))

from core.encoder_runtime import encode_applicant_payload
from retrieval.neighbors import retrieve_neighbors, summarize_neighbor_stats
from retrieval.neo4j.evidence import account_graph_evidence
from retrieval.neo4j.upsert_observation import upsert_observation
from workflow.debate_workflow import CreditDebateWorkflow


def _safe(x, default):
    return x if x is not None else default


async def main():
    applicant = {
        "age": 24,
        "gender": "Female",
        "marital_status": "Married",
        "education_level": "Bachelor's",
        "annual_income": 55579.39,
        "monthly_income": 4631.62,
        "employment_status": "Employed",
        "debt_to_income_ratio": 0.351,
        "credit_score": 606,
        "loan_amount": 17149.57,
        "loan_purpose": "Car",
        "interest_rate": 12.4,
        "loan_term": 36,
        "installment": 572.89,
        "grade_subgrade": "E4",
        "num_of_open_accounts": 4,
        "total_credit_limit": 56281.81,
        "current_balance": 47970.87,
        "delinquency_history": 2,
        "public_records": 0,
        "num_of_delinquencies": 2,

        # ID métier libre
        "applicant_id": 333543,

        # -------------------------------
        # MODE A (existing account):
        # graph_account_id exists in Neo4j as Account.id
        # -------------------------------
        "graph_account_id": "CUST_006399",

        # -------------------------------
        # MODE B (new applicant observation):
        # If graph_account_id is missing, you can provide these and we will upsert a neutral observation:
        # "graph_device_id": "DEV_RING_03",
        # "graph_ip_value": "10.250.3.10",
        # "graph_card_id": "CARD_000123",
        # "graph_merchant_id": "M0001",
        # "graph_merchant_name": "SomeShop",
        # "graph_mcc_group": "Retail",
        # "graph_mcc": "5411",
        # -------------------------------
    }

    # 1) Encode applicant → vector for Qdrant
    vec = encode_applicant_payload(applicant)

    # 2) Qdrant neighbors
    neighbors = retrieve_neighbors(vec, applicant_payload=applicant, top_k=10)
    stats = summarize_neighbor_stats(neighbors)

    # 3) Neo4j network evidence
    graph = {"evidence_text": "(Neo4j skipped)", "ring_score": 0.0}
    ring_score = 0.0

    graph_account_id = applicant.get("graph_account_id")
    obs_device = applicant.get("graph_device_id")
    obs_ip = applicant.get("graph_ip_value")

    # If no graph_account_id but we have observation fields -> upsert
    if not graph_account_id and (obs_device or obs_ip):
        graph_account_id = f"OBS_{applicant.get('applicant_id')}"
        try:
            upsert_observation(
                account_id=graph_account_id,
                device_id=obs_device,
                ip_value=obs_ip,
                card_id=applicant.get("graph_card_id"),
                merchant_id=applicant.get("graph_merchant_id"),
                merchant_name=applicant.get("graph_merchant_name"),
                mcc_group=applicant.get("graph_mcc_group"),
                mcc=applicant.get("graph_mcc"),
                amount=applicant.get("transaction_amount"),
                currency=applicant.get("transaction_currency", "TND"),
            )
        except Exception as e:
            graph = {"evidence_text": f"(Neo4j upsert_observation error: {e})", "ring_score": 0.0}
            ring_score = 0.0

    # Now fetch evidence if we have a graph_account_id
    if graph_account_id:
        try:
            graph = account_graph_evidence(str(graph_account_id))
            ring_score = float(graph.get("ring_score") or 0.0)
        except Exception as e:
            graph = {"evidence_text": f"(Neo4j evidence error: {e})", "ring_score": 0.0}
            ring_score = 0.0
    else:
        graph = {
            "evidence_text": "(Neo4j skipped: provide graph_account_id OR provide graph_device_id/graph_ip_value for observation.)",
            "ring_score": 0.0,
        }
        ring_score = 0.0

    # Print summary
    print("\n==============================")
    print("===== RETRIEVAL SUMMARY =====")
    print("==============================")
    print("Applicant ID:", applicant.get("applicant_id"))
    print("Neo4j graph_account_id:", graph_account_id)
    print("Neighbors retrieved:", len(neighbors))
    print("Stats:", stats)

    print("\n----- NEO4J GRAPH EVIDENCE (NETWORK ONLY) -----")
    print(graph.get("evidence_text") if isinstance(graph, dict) else str(graph))
    print("ring_score:", ring_score)

    print("\nTop 5 neighbors:")
    for i, n in enumerate(neighbors[:5], 1):
        print(
            f" {i}) id={n.get('applicant_id')} score={n.get('score')} "
            f"loan_paid_back={n.get('loan_paid_back')} "
            f"highlights={n.get('highlights', [])}"
        )

    # Run workflow
    init_state = {
        "applicant_payload": applicant,
        "neighbors": neighbors,
        "neighbor_stats": stats,

        "graph_evidence": graph,
        "ring_score": ring_score,

        "messages": [],
        "debate_topic": (
            "Should we approve this loan application? "
            "Use Qdrant similarity + Neo4j NETWORK risk (fraud graph)."
        ),
        "stage": "opening",
        "speaker": "risk",
    }

    wf = CreditDebateWorkflow()
    final_state = await wf.run(init_state)

    messages = _safe(final_state.get("messages"), [])
    print("\n==============================")
    print("===== DEBATE TRANSCRIPT =====")
    print("==============================\n")

    for m in messages:
        stage = (m.get("stage") or "unknown").upper()
        speaker = (m.get("speaker") or "unknown").upper()
        content = m.get("content") or ""
        print(f"[{stage}] {speaker}:\n{content}\n")

    print("\n========================")
    print("===== FINAL VERDICT =====")
    print("========================\n")
    print(messages[-1].get("content", "(no verdict text)"))


if __name__ == "__main__":
    asyncio.run(main())
