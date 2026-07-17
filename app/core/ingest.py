"""Ties connector sync output into the searchable index + permission store. Content
and permissions are synced together here for simplicity in v1, but they are stored in
independent structures (DocumentIndex vs PermissionStore) specifically so
permission_sync.py can re-sync ONLY permissions on a tighter schedule without
re-embedding unchanged content — re-embedding on every permission check would be
wasteful, and permissions genuinely do change faster than content."""
from __future__ import annotations
import time

from app.core.chunker import chunk_document
from app.core.identity import IdentityMap
from app.core.permissions import AccessGrant, Document, PermissionStore
from app.core.vector_store import DocumentIndex


class Gateway:
    def __init__(self, collection_name: str, identity_map_path: str, persist_dir: str = "chroma_db"):
        self.index = DocumentIndex(collection_name=collection_name, persist_dir=persist_dir)
        self.permissions = PermissionStore()
        self.identity = IdentityMap(identity_map_path)
        self.documents_by_id: dict[str, Document] = {}

    def ingest(self, documents: list[Document], grants: list[AccessGrant]):
        all_chunks = []
        for doc in documents:
            self.documents_by_id[doc.doc_id] = doc
            all_chunks.extend(chunk_document(doc))
        self.index.add_chunks(all_chunks)

        now = time.time()
        for grant in grants:
            normalized = self.identity.normalize_grant_ids(grant.user_ids)
            self.permissions.set_grant(AccessGrant(doc_id=grant.doc_id, user_ids=normalized, synced_at=now))

    def search_as_user(self, user_id: str, query: str, top_k: int = 6) -> list[dict]:
        """The one method anything user-facing is allowed to call. Over-fetches from
        the (permission-blind) index, then drops any chunk whose source document the
        asking user cannot access — fail-closed by construction, since
        PermissionStore.can_access() itself defaults to False for unknown documents."""
        user_id = self.identity.canonical_id(user_id)
        raw_results = self.index.search(query, top_k=top_k * 4)  # over-fetch to survive filtering
        allowed = [
            r for r in raw_results
            if self.permissions.can_access(user_id, r["chunk"].doc_id)
        ]
        return allowed[:top_k]
