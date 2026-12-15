"""The StateGraph: nodes, edges and the two required routing decisions."""
import os
import sqlite3

from dotenv import load_dotenv
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.sqlite import SqliteStore

from . import nodes
from .schemas import ScoutState

load_dotenv()


def build_graph(memory_path: str | None = None):
    g = StateGraph(ScoutState)
    for name in ("intake", "clarify", "plan", "review_plan", "fetch", "analyse_batch",
                 "gate", "broaden", "aggregate", "write_brief"):
        g.add_node(name, getattr(nodes, name))
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", nodes.route_intake, ["clarify", "plan"])
    g.add_edge("clarify", "intake")
    g.add_edge("plan", "review_plan")
    g.add_edge("review_plan", "fetch")
    g.add_conditional_edges("fetch", nodes.fan_out, ["analyse_batch", "gate"])
    g.add_edge("analyse_batch", "gate")
    g.add_conditional_edges("gate", nodes.route_gate, ["broaden", "aggregate"])
    g.add_edge("broaden", "fetch")
    g.add_edge("aggregate", "write_brief")
    g.add_edge("write_brief", END)

    path = memory_path or os.getenv("MEMORY_DB", "memory.sqlite")
    store = SqliteStore(sqlite3.connect(path, check_same_thread=False, isolation_level=None))
    store.setup()  # long-term preferences; survives restarts
    return g.compile(checkpointer=MemorySaver(), store=store)
