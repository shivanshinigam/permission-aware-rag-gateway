"""Answers a user's question using ONLY chunks that survived the permission filter in
Gateway.search_as_user. The LLM is never shown a chunk the asking user can't access —
this is enforced upstream, not by asking the model to behave; a permission bug here
would be a data leak regardless of how well-behaved the model's response is."""
from __future__ import annotations
import json

from app.core.cost_tracker import CostTracker
from app.core.ingest import Gateway
from app.core.llm_client import LLMClient

QA_SYSTEM_PROMPT = """You are an internal company assistant. You will be given excerpts \
from internal documents the ASKING USER IS ALREADY CONFIRMED TO HAVE ACCESS TO, followed \
by their question. Answer using only these excerpts. If the excerpts don't contain the \
answer, say so plainly rather than guessing — do not use outside/general knowledge.

Respond as JSON: {"answer": "...", "grounded": true|false}
Respond with ONLY the JSON.
"""


def answer_as_user(gateway: Gateway, user_id: str, question: str, cost: CostTracker, top_k: int = 6) -> dict:
    results = gateway.search_as_user(user_id, question, top_k=top_k)

    if not results:
        # Either nothing relevant exists, or it exists but this user can't see it —
        # from the caller's perspective these must look identical, otherwise the
        # absence of an answer itself leaks information ("it said nothing, so the
        # salary doc must exist and I'm just not allowed to see it").
        return {
            "answer": "I don't have any information accessible to you that answers this question.",
            "grounded": False,
            "sources": [],
        }

    excerpts = "\n\n".join(
        f"[source: {gateway.documents_by_id[r['chunk'].doc_id].title}] {r['chunk'].text}"
        for r in results
    )
    prompt = f"Excerpts:\n\n{excerpts}\n\nQuestion: {question}"

    llm = LLMClient()
    response = llm.generate(QA_SYSTEM_PROMPT, [{"role": "user", "content": prompt}])
    cost.record(response.input_tokens, response.output_tokens, label="qa")

    text = response.text.strip().strip("`")
    if text.startswith("json"):
        text = text[4:]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = {"answer": response.text, "grounded": False}

    parsed["sources"] = [
        {"title": gateway.documents_by_id[r["chunk"].doc_id].title, "doc_id": r["chunk"].doc_id}
        for r in results
    ]
    return parsed
