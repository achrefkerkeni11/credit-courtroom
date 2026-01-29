from langgraph.graph import StateGraph, END
from workflow.debate_state import DebateState
from workflow.nodes import (
    RiskAgentNode, AdvocateAgentNode, ModeratorNode, JudgeNode,
    NODE_RISK, NODE_ADV, NODE_MOD, NODE_JUDGE
)

def _route_from_state(state: DebateState) -> str:
    """
    Decide next node based on the updated state coming from ModeratorNode.
    ModeratorNode updates: stage + speaker.
    """
    stage = state.get("stage", "opening")
    speaker = state.get("speaker", "risk")

    # If verdict reached, go judge
    if stage == "verdict" or speaker == "judge":
        return NODE_JUDGE

    # Otherwise route based on whose turn it is
    if speaker == "risk":
        return NODE_RISK
    if speaker == "advocate":
        return NODE_ADV

    # Fallback: go judge (safe)
    return NODE_JUDGE


class CreditDebateWorkflow:
    def _build(self) -> StateGraph:
        g = StateGraph(DebateState)

        g.add_node(NODE_RISK, RiskAgentNode())
        g.add_node(NODE_ADV, AdvocateAgentNode())
        g.add_node(NODE_MOD, ModeratorNode())
        g.add_node(NODE_JUDGE, JudgeNode())

        # Entry
        g.set_entry_point(NODE_RISK)

        # risk -> moderator, advocate -> moderator
        g.add_edge(NODE_RISK, NODE_MOD)
        g.add_edge(NODE_ADV, NODE_MOD)

        # moderator -> (risk / advocate / judge) using conditional routing
        g.add_conditional_edges(
            NODE_MOD,
            _route_from_state,
            {
                NODE_RISK: NODE_RISK,
                NODE_ADV: NODE_ADV,
                NODE_JUDGE: NODE_JUDGE,
            },
        )

        # judge -> END
        g.add_edge(NODE_JUDGE, END)

        return g

    async def run(self, initial_state: DebateState):
        graph = self._build().compile()
        return await graph.ainvoke(initial_state, config={"recursion_limit": 50})
