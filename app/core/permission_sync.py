"""Re-syncs ONLY permissions (not content) on a schedule. This is the piece most naive
RAG pipelines skip entirely: they index once and never revisit access control, so
someone who leaves a team — or a doc that gets shared more broadly — silently goes
stale in the system. A doc's content rarely changes; who can see it changes constantly
(offboarding, team moves, a share link being sent). Splitting this from content sync
means permission staleness has its own, tighter bound, independent of how often the
expensive re-embedding pass runs."""
from __future__ import annotations
import time

from app.connectors.google_drive import GoogleDriveConnector
from app.connectors.slack import SlackConnector
from app.core.ingest import Gateway
from app.core.permissions import AccessGrant


class PermissionSyncer:
    def __init__(self, gateway: Gateway, drive: GoogleDriveConnector | None, slack: SlackConnector | None):
        self.gateway = gateway
        self.drive = drive
        self.slack = slack

    def sync_once(self) -> dict:
        """Re-fetches the access-grant list for every already-known document and
        updates the permission store in place — no re-embedding, no content re-fetch."""
        updated = 0
        now = time.time()

        for doc_id, doc in list(self.gateway.documents_by_id.items()):
            if doc.source.value == "google_drive" and self.drive:
                raw_ids = self.drive.fetch_permissions(doc.native_id)
            elif doc.source.value == "slack" and self.slack:
                raw_ids = self.slack.fetch_channel_members(doc.native_id)
            else:
                continue

            normalized = self.gateway.identity.normalize_grant_ids(raw_ids)
            self.gateway.permissions.set_grant(AccessGrant(doc_id=doc_id, user_ids=normalized, synced_at=now))
            updated += 1

        return {"documents_resynced": updated, "synced_at": now}

    def staleness_report(self, max_age_seconds: float) -> list[dict]:
        """Documents whose permission grant hasn't been refreshed within the given
        bound — the concrete, checkable claim a real product would page someone on."""
        now = time.time()
        stale = []
        for doc_id in self.gateway.permissions.all_doc_ids():
            grant = self.gateway.permissions.grant_for(doc_id)
            age = now - grant.synced_at
            if age > max_age_seconds:
                stale.append({"doc_id": doc_id, "age_seconds": age})
        return stale
