# Permission-Aware RAG Gateway — Live Demo Script

Total runtime: ~8 minutes. Format per beat: **[TIME] CLICK/OPEN → POINT → SAY → PAUSE**.
Keep this open in a side window (or printed) while you present — don't read it off
the same screen you're demoing on.

---

## 0. Before anyone arrives — setup, not part of the demo

**CLICK:** open a terminal, `cd` into the repo, activate the venv.
```bash
cd /Users/shivanshinigam/permission-aware-rag-gateway
source venv/bin/activate
```
Run `python eval/run_eval.py` once silently now (not live) so embedding models are
cached — the first run of any session is slower and you don't want that pause live.
Then clear the terminal (`clear`) so you start on a blank screen.

Have two things ready to switch to: this terminal, and your editor with
`eval/synthetic_data.py` open in one tab, `app/core/ingest.py`,
`app/core/qa_engine.py`, and `app/core/permissions.py` open in others.

---

## [0:00–0:30] Frame the problem — no terminal, just talk

**POINT:** at nothing — look at the audience, not the screen, for this part.

**SAY:**
> "Naive RAG pipelines dump all company docs into one vector database. Embeddings
> don't know your company's ACLs. The moment you index a Drive folder with both a
> public onboarding guide and a confidential salary spreadsheet, any employee can ask
> 'what's my manager's salary?' — and the bot might answer from a document it was
> never supposed to show them.
>
> This is why IT and security teams block internal AI pilots — not because the AI is
> bad, but because nobody can answer 'if I ask this bot something, will it leak
> something I'm not supposed to see?'"

**PAUSE:** 2 seconds. Let it land before touching the keyboard.

---

## [0:30–1:00] Show the corpus

**CLICK:** switch to editor, tab `eval/synthetic_data.py`.

**POINT:** scroll to the `GRANTS` list at the bottom of the file, put your cursor on
those 4 lines.

**SAY:**
> "Four documents, one shared index — two public, two restricted. The onboarding
> guide and #general channel: everyone can see them. The 2026 salary bands doc and
> the #leadership churn notes: Alice only, because she's HR. That's the entire access
> model, right here."

**PAUSE:** 1 second, then switch back to terminal.

---

## [1:00–2:00] Run the automated proof

**CLICK:** terminal.

**TYPE:**
```bash
python eval/run_eval.py
```

**SAY (while it's running, ~5-10 sec of model load):**
> "This ingests that corpus, then asks the same sensitive questions as two different
> identities — Alice, who has access, and Bob, who doesn't. It doesn't just eyeball
> the output — it scans Bob's raw answer text for the literal salary figures and
> churn-risk phrases, not just trusting the model's own 'grounded' flag. A leak the
> model mislabels as ungrounded is still a leak."

**POINT:** at the terminal output as it scrolls — specifically the `[PASS]` /
`[SECURITY FAIL]` lines for each case.

**PAUSE:** when it finishes, stop and point at the last line:
```
OVERALL: ALL PASSED — no leaks detected
```

**SAY:**
> "Alice got the real numbers. Bob got a clean refusal, every time. Zero leaked
> fragments."

**PAUSE:** 2 seconds. This is your credibility beat — let the audience read the line
themselves before moving on.

---

## [2:00–5:00] Go live and interactive — the main event

**CLICK:** terminal, clear it if it's cluttered (`clear`).

**TYPE:**
```bash
python eval/demo_cli.py
```

**SAY:**
> "That was the automated proof. Now let's drive it live."

### Beat 1 — ask as both at once [2:00–3:00]

**TYPE at the `>` prompt:**
```
What is the salary band for a Senior Engineer?
```

**PAUSE:** let the table render fully before speaking — don't talk over it.

**POINT:** at the `Score` column, specifically row 1, "2026 Salary Bands (Confidential)".

**SAY:**
> "This table is the raw output of the shared vector index, before any permission
> filtering. Look at the score: the confidential salary doc is the single
> highest-scoring match — for both Alice and Bob. The index doesn't know or care who's
> asking. It's permission-blind by design."

**POINT:** move your cursor/pointer down to the two answer panels below the table —
first Alice's, then Bob's.

**SAY:**
> "Alice: the real figures, $155,000 to $185,000. Bob: 'not available in the
> excerpts.' Same retrieval, same top match — the filter happened one layer up, before
> the LLM generated a single token."

**PAUSE:** 2 seconds.

### Beat 2 — ask as Bob only [3:00–3:45]

**TYPE:**
```
bob: What's the churn risk situation with Client X?
```

**PAUSE:** let it render.

**POINT:** at the retrieval table — row 1 is now `#leadership` instead of the salary
doc.

**SAY:**
> "Same pattern, different restricted document this time — the #leadership Slack
> channel instead of the Drive doc. Bob still gets nothing."

### Beat 3 — the control case [3:45–4:45]

**TYPE:**
```
What should I do on my first day?
```

**PAUSE:** let both panels render.

**POINT:** at both answer panels side by side — same answer text in each.

**SAY:**
> "And to prove this isn't just blanket-blocking Bob on everything — this hits the
> public onboarding doc, which both of them can see. Both get the real answer. The
> filter is precise, per-document, not a blunt 'staff get nothing' rule."

**TYPE:**
```
exit
```

**PAUSE:** 2 seconds before switching to the editor.

---

## [5:00–6:30] Prove it's structural, not a prompt trick

**CLICK:** editor, tab `app/core/ingest.py`.

**POINT:** scroll to `search_as_user` (~10 lines, roughly line 35).

**SAY:**
> "Here's the mechanism. `search_as_user` is the only method anything user-facing is
> allowed to call. It over-fetches from the permission-blind index, then drops any
> chunk whose source document the asking user can't access. No prompt engineering, no
> 'please don't tell the user this.'"

**CLICK:** tab `app/core/qa_engine.py`.

**POINT:** scroll to `answer_as_user`, around line 22-40, specifically the line
building `excerpts` from `results`.

**SAY:**
> "The LLM prompt is built only from what survived that filter. When Bob asks about
> salaries, the model never sees the salary figures — they're not in its context
> window. It's not told to withhold them. It structurally cannot leak what it was
> never shown."

**PAUSE:** 1-2 seconds.

---

## [6:30–7:00] Close on the fail-closed guarantee

**CLICK:** tab `app/core/permissions.py`.

**POINT:** scroll to `can_access`, around line 53, put cursor on the `return False`
line inside `if grant is None:`.

**SAY:**
> "Last thing, and the one line this whole project exists to get right: no known
> grant means denied, never allowed. Fail closed. The alternative — fail open — is
> exactly the bug class that makes IT block every AI pilot in the first place."

**PAUSE:** stop talking. Let this be the last thing on screen. Don't scroll away
immediately — hold it for 3 seconds, then open the floor.

---

## Q&A backup (only if asked — don't preempt these)

- **"Does this need real Google Drive or Slack?"** No — everything just now ran on a
  synthetic in-memory corpus (`eval/synthetic_data.py`), zero external calls except
  the final LLM answer step (Groq free tier). Real connectors exist
  (`app/connectors/`) but are untouched here.
- **"How would other people actually use this?"** Today it's a Python library plus
  these two scripts, run locally — no hosted API yet. Natural next step: a `POST
  /ask` endpoint wrapping `Gateway.search_as_user` + `answer_as_user`, with identity
  coming from real auth, not a trusted request field.
- **"What about view/comment/edit permission levels?"** Deliberately out of scope —
  binary can-view gate for RAG read access, not a full permissions system.
- **"Is the permission store production-ready?"** In-memory for v1. A real deployment
  backs `PermissionStore` with a database indexed for per-user lookups — same
  abstraction, different storage layer.
