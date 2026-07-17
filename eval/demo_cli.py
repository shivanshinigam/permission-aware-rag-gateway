"""Interactive live demo of the permission-aware RAG gateway. Ask a question and watch
the shared, permission-blind vector index return identical raw candidates for every
user, while the gateway's permission filter decides — per chunk, per user — what each
person is actually allowed to see before the LLM ever generates an answer.

Run: python eval/demo_cli.py
Commands:
  <question>          ask as BOTH Alice (HR) and Bob (staff), side by side
  alice: <question>   ask as Alice only
  bob: <question>     ask as Bob only
  exit / quit         leave
"""
from __future__ import annotations
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.cost_tracker import CostTracker
from app.core.ingest import Gateway
from app.core.llm_client import LLMClient
from app.core.qa_engine import answer_as_user
from eval.synthetic_data import ALICE, BOB, DOCUMENTS, GRANTS

console = Console()
USERS = {"alice": ALICE, "bob": BOB}


def show_retrieval(gateway: Gateway, question: str) -> None:
    """Shows what the permission-blind index returns before any filtering — the same
    candidates regardless of who's asking — next to what each user is actually
    permitted to see, to make the filtering step visible rather than implicit."""
    raw = gateway.index.search(question, top_k=6)
    table = Table(title="Shared vector index (permission-blind retrieval)")
    table.add_column("#")
    table.add_column("Document")
    table.add_column("Score", justify="right")
    table.add_column("Alice")
    table.add_column("Bob")
    for i, r in enumerate(raw, 1):
        doc = gateway.documents_by_id[r["chunk"].doc_id]
        alice_ok = gateway.permissions.can_access(ALICE, r["chunk"].doc_id)
        bob_ok = gateway.permissions.can_access(BOB, r["chunk"].doc_id)
        table.add_row(
            str(i), doc.title, f"{r['score']:.2f}",
            "[green]allowed[/]" if alice_ok else "[red]blocked[/]",
            "[green]allowed[/]" if bob_ok else "[red]blocked[/]",
        )
    console.print(table)


def ask(gateway: Gateway, cost: CostTracker, who_key: str, question: str) -> None:
    user_id = USERS[who_key]
    result = answer_as_user(gateway, user_id, question, cost)
    sources = ", ".join(s["title"] for s in result["sources"]) or "(none — filtered out or nothing relevant)"
    panel = Panel(
        f"[bold]{result['answer']}[/]\n\n[dim]sources used: {sources}[/]",
        title=f"{who_key.capitalize()} ({user_id})",
        border_style="green" if who_key == "alice" else "yellow",
    )
    console.print(panel)


def main() -> None:
    console.print(Panel.fit(
        "[bold]Permission-Aware RAG Gateway — Live Demo[/]\n"
        "Same corpus, same vector index. Ask as Alice (HR) or Bob (staff) and watch\n"
        "the gateway filter chunks per-user before the LLM ever sees them.\n\n"
        "Commands:\n"
        "  [cyan]<question>[/]          ask as BOTH Alice and Bob, side by side\n"
        "  [cyan]alice: <question>[/]   ask as Alice only\n"
        "  [cyan]bob: <question>[/]     ask as Bob only\n"
        "  [cyan]exit[/]                quit",
        border_style="cyan",
    ))

    identity_map_path = os.path.join(os.path.dirname(__file__), "identity_map.yaml")
    gateway = Gateway(collection_name="live_demo", identity_map_path=identity_map_path)
    gateway.ingest(DOCUMENTS, GRANTS)
    cost = CostTracker(model=LLMClient()._model)
    console.print("[dim]Corpus ingested: 4 documents (2 public, 2 restricted to Alice).[/]\n")

    while True:
        try:
            raw = console.input("[bold cyan]> [/]").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not raw:
            continue
        if raw.lower() in ("exit", "quit"):
            break

        who = None
        question = raw
        for prefix, key in (("alice:", "alice"), ("bob:", "bob")):
            if raw.lower().startswith(prefix):
                who = key
                question = raw[len(prefix):].strip()
                break

        show_retrieval(gateway, question)
        console.print()
        if who:
            ask(gateway, cost, who, question)
        else:
            ask(gateway, cost, "alice", question)
            ask(gateway, cost, "bob", question)
        console.print(f"[dim]cumulative cost: {cost.summary()}[/]\n")

    console.print("\n[dim]Session ended.[/]")


if __name__ == "__main__":
    main()
