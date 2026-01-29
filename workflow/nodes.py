# workflow/nodes.py
from typing import Dict, Any
import re

from configs.settings import settings
from workflow.debate_state import DebateState
from workflow.utils import create_msg, history
from workflow.llm import build_chain
from workflow.prompts import (
    RISK_SYSTEM, RISK_HUMAN,
    ADV_SYSTEM, ADV_HUMAN,
    MOD_SYSTEM, MOD_HUMAN,
    JUDGE_SYSTEM, JUDGE_HUMAN
)

# Node names (must match debate_workflow.py)
NODE_RISK = "risk_agent"
NODE_ADV = "advocate_agent"
NODE_MOD = "moderator"
NODE_JUDGE = "judge"


def _fmt_neighbors(neighbors):
    neighbors = neighbors or []
    lines = []
    for i, n in enumerate(neighbors[:10], 1):
        score = n.get("score")
        try:
            score_s = f"{float(score):.3f}"
        except Exception:
            score_s = "n/a"
        summ = (n.get("summary") or "")[:140]
        lines.append(
            f"{i}) id={n.get('applicant_id')} score={score_s} "
            f"loan_paid_back={n.get('loan_paid_back')} summary={summ}"
        )
    return "\n".join(lines) if lines else "(no neighbors found)"


def _fmt_graph_evidence(state: DebateState) -> str:
    ge = state.get("graph_evidence", None)
    ring_score = state.get("ring_score", None)

    if ge is None:
        return "(no graph evidence available)"

    if isinstance(ge, dict):
        txt = ge.get("evidence_text") or ge.get("text") or ""
        rs = ge.get("ring_score", ring_score)
        if rs is not None:
            return f"{txt}\nRing suspicion score: {rs}"
        return txt or "(graph evidence dict present but empty)"

    if isinstance(ge, str):
        if ring_score is not None:
            return f"{ge}\nRing suspicion score: {ring_score}"
        return ge.strip() or "(graph evidence string present but empty)"

    return str(ge)


def _policy_decision_from_ring_score(ring_score: float) -> str:
    """Deterministic policy gate based on ring_score."""
    if ring_score >= settings.RING_REJECT_THRESHOLD:
        return "REJECT"
    if ring_score >= settings.RING_REVIEW_THRESHOLD:
        return "REVIEW"
    return ""  # no forced decision


def _override_judge_output(raw: str, forced_decision: str) -> str:
    """
    Force the final_decision in the judge output text.
    Keeps the rest of justification intact.
    """
    if not forced_decision:
        return raw

    # Replace existing final_decision line if present
    pattern = re.compile(r"(final_decision\s*:\s*)(APPROVE|REJECT|REVIEW)", re.IGNORECASE)
    if pattern.search(raw):
        raw = pattern.sub(rf"\1{forced_decision}", raw)

    # If not present, prepend it
    if not re.search(r"final_decision\s*:", raw, re.IGNORECASE):
        raw = f"final_decision: {forced_decision}\n" + raw

    # Add explicit note (transparent)
    note = (
        f"\n\n[POLICY OVERRIDE] ring_score policy applied: "
        f"ring_score >= {settings.RING_REJECT_THRESHOLD} => REJECT, "
        f"ring_score >= {settings.RING_REVIEW_THRESHOLD} => REVIEW.\n"
    )
    return raw + note


class RiskAgentNode:
    def __init__(self):
        self.chain = build_chain(RISK_SYSTEM, RISK_HUMAN, temperature=0.2)

    def __call__(self, state: DebateState) -> Dict[str, Any]:
        msgs = state.get("messages", []) or []
        stage = state.get("stage", "opening")

        out = self.chain.invoke({
            "applicant_payload": state.get("applicant_payload", {}) or {},
            "neighbor_stats": state.get("neighbor_stats", {}) or {},
            "neighbors": _fmt_neighbors(state.get("neighbors", [])),
            "graph_evidence": _fmt_graph_evidence(state),
            "ring_score": state.get("ring_score", None),
            "debate_history": history(msgs),
            "stage": stage,
        })

        return {"messages": msgs + [create_msg("risk", out, stage, validated=True)]}


class AdvocateAgentNode:
    def __init__(self):
        self.chain = build_chain(ADV_SYSTEM, ADV_HUMAN, temperature=0.3)

    def __call__(self, state: DebateState) -> Dict[str, Any]:
        msgs = state.get("messages", []) or []
        stage = state.get("stage", "rebuttal")

        opponent = ""
        for m in reversed(msgs):
            if m.get("speaker") == "risk":
                opponent = m.get("content", "")
                break

        out = self.chain.invoke({
            "applicant_payload": state.get("applicant_payload", {}) or {},
            "neighbor_stats": state.get("neighbor_stats", {}) or {},
            "neighbors": _fmt_neighbors(state.get("neighbors", [])),
            "graph_evidence": _fmt_graph_evidence(state),
            "ring_score": state.get("ring_score", None),
            "opponent_statement": opponent,
            "debate_history": history(msgs),
            "stage": stage,
        })

        return {"messages": msgs + [create_msg("advocate", out, stage, validated=True)]}


class ModeratorNode:
    def __init__(self):
        self.chain = build_chain(MOD_SYSTEM, MOD_HUMAN, temperature=0.0)

    def __call__(self, state: DebateState) -> Dict[str, Any]:
        stage = state.get("stage", "opening")
        speaker = state.get("speaker", "risk")

        if stage == "opening" and speaker == "risk":
            return {"stage": "rebuttal", "speaker": "advocate"}

        if stage == "rebuttal" and speaker == "advocate":
            return {"stage": "counter", "speaker": "risk"}

        if stage == "counter" and speaker == "risk":
            return {"stage": "final_argument", "speaker": "advocate"}

        if stage == "final_argument" and speaker == "advocate":
            return {"stage": "verdict", "speaker": "judge"}

        return {"stage": "verdict", "speaker": "judge"}


class JudgeNode:
    def __init__(self):
        self.chain = build_chain(JUDGE_SYSTEM, JUDGE_HUMAN, temperature=0.0)

    def __call__(self, state: DebateState) -> Dict[str, Any]:
        msgs = state.get("messages", []) or []

        ring_score = 0.0
        try:
            ring_score = float(state.get("ring_score") or 0.0)
        except Exception:
            ring_score = 0.0

        out = self.chain.invoke({
            "applicant_payload": state.get("applicant_payload", {}) or {},
            "neighbor_stats": state.get("neighbor_stats", {}) or {},
            "neighbors": _fmt_neighbors(state.get("neighbors", [])),
            "graph_evidence": _fmt_graph_evidence(state),
            "ring_score": ring_score,
            "debate_history": history(msgs),
        })

        # ✅ deterministic policy override (prevents “APPROVE” when ring_score is HIGH)
        forced = _policy_decision_from_ring_score(ring_score)
        out = _override_judge_output(out, forced)

        verdict_msg = create_msg("judge", out, "verdict", validated=True)
        return {
            "messages": msgs + [verdict_msg],
            "judge_verdict": {"raw": out, "ring_score": ring_score, "forced_decision": forced},
            "stage": "verdict",
            "speaker": "judge",
        }
