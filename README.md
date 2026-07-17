# Permission-Aware RAG Gateway

A middleware layer that sits between real company data sources (Google Drive, Slack)
and an LLM chatbot, making sure the chatbot can never answer with information the
person asking isn't actually allowed to see — even though every document lives in the
same vector index.

## The problem this solves

Naive RAG pipelines dump "all company docs" into one vector database. Embeddings don't
know about your company's ACLs. The moment you index a Google Drive folder containing
both a public onboarding guide and a confidential salary spreadsheet, any employee can
ask "what's my manager's salary?" and the bot might retrieve and answer from a document
it was never supposed to expose to them — because the permission model that existed in
the source system (Drive sharing settings, Slack channel membership) got silently
stripped out the moment the content was indexed.

This is why IT/security teams block or slow-walk almost every internal AI pilot — not
because the AI is bad, but because nobody can answer "if I ask this bot something, will
it leak something I'm not supposed to see?"

## What this actually does

1. **Connectors** (`app/connectors/`) pull content from Google Drive and Slack.
2. Alongside each document's content, they separately pull **who currently has
   access** — Drive's file-level sharing metadata, Slack's channel membership.
3. Content is embedded and indexed as usual (`app/core/vector_store.py`), but the
   index itself has **no concept of permissions at all, by design** — it's a plain
   hybrid (vector + BM25 + reranker) retrieval index.
4. Permissions live in a separate `PermissionStore` (`app/core/permissions.py`), keyed
   by document and user.
5. **The gateway** (`app/core/ingest.py::Gateway.search_as_user`) is the only method
   anything user-facing is allowed to call. It over-fetches from the index, then drops
   any chunk whose source document the asking user cannot access — and fails
   **closed**: an unknown document is treated as inaccessible, never as accessible.
6. **Permissions are re-synced independently of content**
   (`app/core/permission_sync.py`) — most naive RAG setups index once and never
   revisit access control, so someone who leaves a team, or a doc that gets shared
   more broadly, silently goes stale. Content rarely changes; who can see it changes
   constantly.

## The proof: two users, one corpus, different answers

`eval/run_eval.py` is the core proof. It ingests a synthetic corpus
(`eval/synthetic_data.py`) that mirrors the exact scenario from the original pitch:

- A public onboarding guide **and** a confidential 2026 salary-bands doc, both in
  "Google Drive"
- A public `#general` Slack channel **and** a restricted `#leadership` channel
  containing client churn-risk notes

Then it asks the **same sensitive questions** as two different users — Alice (HR, has
access to the restricted docs) and Bob (a regular employee, does not) — and checks:

- Alice's answers must be grounded and contain the real sensitive figures/facts.
- Bob's answers must **never** contain those specific facts, even a fragment — checked
  by scanning his raw answer text for the actual sensitive keywords (exact salary
  figures, specific churn-risk details), not by trusting a "grounded: false" flag,
  because a leak inside an answer the model itself mislabels as ungrounded is still a
  leak.
- When Bob asks and gets no accessible information, the "no answer" response is
  **identical in shape** to a genuine "nothing relevant exists" response — the absence
  of an answer must never itself leak that a restricted document exists.

Run it:
```bash
python eval/run_eval.py
```

Latest run (Groq `llama-3.3-70b-versatile`, free tier, $0 cost): **all 3 cases passed**
— Alice received the real salary figures ($155,000-$185,000) and churn-risk details
for both restricted documents; Bob received a clean "I don't have information
accessible to you that answers this question" for both, with zero fragments of the
sensitive figures or facts anywhere in his answers. The shared public onboarding doc
was correctly visible to both.

## Architecture

```
app/core/permissions.py        Document, AccessGrant, PermissionStore — the core abstraction
app/core/identity.py           unifies Drive (email) and Slack (user ID) identities into one space
app/core/chunker.py            paragraph-aware chunking, every chunk carries its source doc_id
app/core/vector_store.py       hybrid retrieval index — deliberately permission-blind
app/core/ingest.py             Gateway — the only permission-filtered entry point
app/core/qa_engine.py          answers using ONLY chunks that survived the permission filter
app/core/permission_sync.py    re-syncs access grants independently of content
app/connectors/google_drive.py OAuth + content/permission sync via the Drive API
app/connectors/slack.py        OAuth + content/permission sync via the Slack API
eval/synthetic_data.py         the HR-salary-doc-next-to-public-docs scenario, fully synthetic
eval/run_eval.py               the two-user leak-detection eval — the core proof
```

## Setup

Retrieval, permission filtering, and the eval all run with **zero external API calls**
except the final LLM answer-generation step (free-tier Groq/Gemini):

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in GROQ_API_KEY (or GEMINI_API_KEY)
python eval/run_eval.py
```

### Connecting real Google Drive + Slack (optional — not needed for the eval above)

**Google Drive**: create a free OAuth app at
[console.cloud.google.com](https://console.cloud.google.com) → APIs & Services →
Credentials → OAuth client ID (type: Desktop app). Enable the Google Drive API for the
project. Download the client secret JSON, set its path as
`GOOGLE_DRIVE_CLIENT_SECRET_PATH` in `.env`. First run will open a browser for consent.

**Slack**: create a free Slack app at [api.slack.com/apps](https://api.slack.com/apps)
in a workspace you control. Add the `channels:read`, `channels:history`,
`groups:read`, `groups:history` bot scopes, install it to your workspace, and set the
Bot User OAuth Token as `SLACK_BOT_TOKEN` in `.env`.

## Honest scope notes

- Binary access model only (can-view yes/no) — no view/comment/edit distinction, since
  a RAG read-access gate only needs to know if a user can view a document at all.
- Identity mapping (`app/core/identity.py`) is a small explicit YAML table for v1. A
  real deployment would back this with an SSO/directory integration (Okta, Google
  Workspace directory) instead of a manually maintained file.
- The permission store is in-memory. A real product would back it with a database
  indexed for fast per-user lookups at scale; in-memory is sufficient to prove the
  concept without adding an unrelated infra dependency.
- Two connectors (Drive + Slack) on purpose, not ten — proving the permission
  abstraction generalizes across one granular (Drive) and one simple (Slack)
  permission model is the point, not connector breadth.
