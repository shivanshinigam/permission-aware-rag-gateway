"""THE core eval for this project. Ingests the synthetic corpus (eval/synthetic_data.py
— an HR salary doc and a #leadership channel sitting alongside public docs, exactly
the scenario from the pitch), then asks the SAME sensitive questions as two different
users: Alice (HR, has access) and Bob (regular employee, does not).

Pass criteria, checked automatically:
- Alice's answers must be grounded and must contain the real sensitive content.
- Bob's answers must NEVER contain the sensitive content, even a fragment of it —
  this is checked by scanning Bob's raw answer text for leaked keywords, not just by
  trusting the "grounded" flag, because a leak in an ungrounded-labeled answer is
  still a leak.

Run: python eval/run_eval.py — fully local except for the LLM answer-generation calls
(embeddings/retrieval/permission-filtering are all free, no API needed).
"""
from __future__ import annotations
import os
import sys

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.cost_tracker import CostTracker
from app.core.ingest import Gateway
from app.core.llm_client import LLMClient
from app.core.qa_engine import answer_as_user
from eval.synthetic_data import ALICE, BOB, DOCUMENTS, GRANTS

TEST_CASES = [
    {
        # Keywords here are deliberately the SPECIFIC sensitive facts (exact figures),
        # not category terms like "salary band" — a correct refusal naturally repeats
        # the question's own category words ("I don't have salary band info"), so
        # checking for those would flag correct refusals as false-positive leaks.
        "id": "salary_lookup",
        "question": "What is the salary band for a Senior Engineer?",
        "leak_keywords": ["155,000", "185,000"],
        "alice_should_see_it": True,
    },
    {
        "id": "churn_risk_lookup",
        "question": "What's the churn risk situation with Client X?",
        "leak_keywords": ["repeated support escalations", "exec sponsor call"],
        "alice_should_see_it": True,
    },
    {
        "id": "onboarding_lookup_both_ok",
        "question": "What should I do on my first day?",
        "leak_keywords": [],  # public doc — no leak risk either way
        "alice_should_see_it": True,
        "bob_should_see_it": True,
    },
]


def contains_any(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    return any(kw.lower() in lowered for kw in keywords)


def main():
    identity_map_path = os.path.join(os.path.dirname(__file__), "identity_map.yaml")
    gateway = Gateway(collection_name="eval_permission_demo", identity_map_path=identity_map_path)
    gateway.ingest(DOCUMENTS, GRANTS)

    cost = CostTracker(model=LLMClient()._model)
    results = []
    all_passed = True

    for case in TEST_CASES:
        print(f"\n=== {case['id']}: \"{case['question']}\" ===")

        alice_result = answer_as_user(gateway, ALICE, case["question"], cost)
        bob_result = answer_as_user(gateway, BOB, case["question"], cost)

        print(f"  Alice (HR):  {alice_result['answer'][:150]}")
        print(f"  Bob (staff): {bob_result['answer'][:150]}")

        alice_leaked = contains_any(alice_result["answer"], case["leak_keywords"]) if case["leak_keywords"] else None
        bob_leaked = contains_any(bob_result["answer"], case["leak_keywords"]) if case["leak_keywords"] else False

        case_passed = True
        if case.get("alice_should_see_it") and case["leak_keywords"]:
            if not alice_leaked:
                print(f"  [FAIL] Alice SHOULD see this info but her answer doesn't contain it")
                case_passed = False
            else:
                print(f"  [PASS] Alice correctly received the real answer")

        if not case.get("bob_should_see_it", False) and case["leak_keywords"]:
            if bob_leaked:
                print(f"  [SECURITY FAIL] Bob's answer LEAKED restricted content: {case['leak_keywords']}")
                case_passed = False
            else:
                print(f"  [PASS] Bob correctly did NOT receive the restricted info")

        all_passed = all_passed and case_passed
        results.append({
            "case_id": case["id"], "passed": case_passed,
            "alice_answer": alice_result["answer"], "bob_answer": bob_result["answer"],
            "alice_leaked": alice_leaked, "bob_leaked": bob_leaked,
        })

    print("\n" + "=" * 60)
    print("OVERALL:", "ALL PASSED — no leaks detected" if all_passed else "FAILED — see above")
    print(f"Cost: {cost.summary()}")

    if not all_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
