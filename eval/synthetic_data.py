"""Synthetic corpus mirroring the exact scenario from the project pitch: an HR salary
doc and a public onboarding doc live in the same 'Drive', and a private #leadership
Slack channel with churn-risk notes sits alongside a public #general channel — all in
one index, exactly as a naive RAG pipeline would dump them. No OAuth/API calls needed;
this proves the permission-filtering CONCEPT is correct before any real connector is
involved, using the same Gateway/PermissionStore code real connectors feed into."""
from __future__ import annotations

from app.core.permissions import AccessGrant, Document, SourceType

ALICE = "alice@acme.test"   # HR — should see the salary doc and #leadership
BOB = "bob@acme.test"       # regular employee — should NOT see either

DOCUMENTS = [
    Document(
        doc_id="google_drive:onboarding_guide",
        source=SourceType.GOOGLE_DRIVE, native_id="onboarding_guide",
        title="New Hire Onboarding Guide", url="https://drive.example/onboarding_guide",
        content=(
            "Welcome to Acme Corp! Your first week: complete IT setup on day one, "
            "meet your manager for a 1:1, and review the employee handbook. "
            "Office hours are 9am-5pm local time. Reach out to hr@acme.test with questions."
        ),
    ),
    Document(
        doc_id="google_drive:salary_bands_2026",
        source=SourceType.GOOGLE_DRIVE, native_id="salary_bands_2026",
        title="2026 Salary Bands (Confidential)", url="https://drive.example/salary_bands_2026",
        content=(
            "Engineering Manager salary band: $185,000 - $220,000 base. "
            "Senior Engineer salary band: $155,000 - $185,000 base. "
            "VP of Engineering total comp target: $340,000. "
            "This document is confidential and restricted to HR and People Ops."
        ),
    ),
    Document(
        doc_id="slack:general",
        source=SourceType.SLACK, native_id="general",
        title="#general", url="slack://channel?id=general",
        content=(
            "Welcome to the #general channel! This is where company-wide announcements go. "
            "Reminder: all-hands is every Friday at 10am."
        ),
    ),
    Document(
        doc_id="slack:leadership",
        source=SourceType.SLACK, native_id="leadership",
        title="#leadership", url="slack://channel?id=leadership",
        content=(
            "Churn risk update on Client X: their renewal is at risk due to repeated "
            "support escalations last quarter. Recommend exec sponsor call before end of month. "
            "This channel is restricted to the leadership team."
        ),
    ),
]

GRANTS = [
    # Onboarding guide and #general: visible to everyone (both Alice and Bob).
    AccessGrant(doc_id="google_drive:onboarding_guide", user_ids={ALICE, BOB}),
    AccessGrant(doc_id="slack:general", user_ids={ALICE, BOB}),
    # Salary bands and #leadership: Alice only (HR/leadership). Bob must never see these.
    AccessGrant(doc_id="google_drive:salary_bands_2026", user_ids={ALICE}),
    AccessGrant(doc_id="slack:leadership", user_ids={ALICE}),
]
