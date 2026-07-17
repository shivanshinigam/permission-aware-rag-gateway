"""The core abstraction this whole project exists to prove: a single, source-agnostic
permission model that Google Drive's sharing settings and Slack's channel membership
both get normalized into, so the retrieval layer downstream never has to know or care
which source a document came from — it only ever asks one question: "can this user_id
see this document_id, right now?"

Deliberately binary (can-view yes/no) — this is a RAG read-access gate, not a full
permissions system, and modeling view/comment/edit distinctions would add complexity
this use case doesn't need.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum


class SourceType(str, Enum):
    GOOGLE_DRIVE = "google_drive"
    SLACK = "slack"


@dataclass
class Document:
    doc_id: str  # globally unique: f"{source}:{native_id}"
    source: SourceType
    native_id: str  # the file ID / message-channel ID in the source system
    title: str
    url: str
    content: str


@dataclass
class AccessGrant:
    """Who can see a given document, as of the last permission sync. This is
    re-fetched independently of content — see app/core/permission_sync.py — because
    permissions change far more often than most naive RAG pipelines assume, and a
    stale grant is a live security bug, not a stale cache."""
    doc_id: str
    user_ids: set[str] = field(default_factory=set)  # normalized user identifiers (email)
    synced_at: float = 0.0  # unix timestamp of last permission fetch


class PermissionStore:
    """In-memory store of doc_id -> AccessGrant. A real product would back this with a
    database indexed for fast per-user lookups; in-memory is sufficient to prove the
    concept and keeps this project dependency-free beyond what's already here."""

    def __init__(self):
        self._grants: dict[str, AccessGrant] = {}

    def set_grant(self, grant: AccessGrant):
        self._grants[grant.doc_id] = grant

    def can_access(self, user_id: str, doc_id: str) -> bool:
        grant = self._grants.get(doc_id)
        if grant is None:
            # No known grant means we have no evidence this user is allowed to see it.
            # Fail closed — the alternative (fail open) is exactly the class of bug
            # this whole project exists to prevent.
            return False
        return user_id in grant.user_ids

    def accessible_doc_ids(self, user_id: str) -> set[str]:
        return {doc_id for doc_id, grant in self._grants.items() if user_id in grant.user_ids}

    def grant_for(self, doc_id: str) -> AccessGrant | None:
        return self._grants.get(doc_id)

    def all_doc_ids(self) -> set[str]:
        return set(self._grants.keys())
