"""Slack connector: treats each channel as a "document" (its recent message history
concatenated), with the permission model being simply "who is currently a member of
this channel." Simpler than Drive's per-file sharing model on purpose — the two
connectors together prove the abstraction in permissions.py generalizes across a
simple permission model (Slack) and a more granular one (Drive)."""
from __future__ import annotations
import os

from slack_sdk import WebClient

from app.core.permissions import AccessGrant, Document, SourceType


class SlackConnector:
    def __init__(self, bot_token: str | None = None):
        self.client = WebClient(token=bot_token or os.environ["SLACK_BOT_TOKEN"])

    def list_channels(self) -> list[dict]:
        result = self.client.conversations_list(types="public_channel,private_channel", limit=100)
        return result["channels"]

    def fetch_channel_messages(self, channel_id: str, limit: int = 200) -> str:
        result = self.client.conversations_history(channel=channel_id, limit=limit)
        messages = result.get("messages", [])
        lines = [m.get("text", "") for m in messages if m.get("text")]
        return "\n".join(reversed(lines))  # oldest first, reads more naturally

    def fetch_channel_members(self, channel_id: str) -> set[str]:
        """Returns member user IDs. Note: Slack user IDs, not emails — the caller is
        responsible for mapping these to the same user-identity space Drive uses
        (see app/core/identity.py) so a single user_id works across both connectors."""
        members = set()
        cursor = None
        while True:
            result = self.client.conversations_members(channel=channel_id, cursor=cursor, limit=200)
            members.update(result.get("members", []))
            cursor = result.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        return members

    def sync(self) -> tuple[list[Document], list[AccessGrant]]:
        documents, grants = [], []
        for ch in self.list_channels():
            channel_id = ch["id"]
            content = self.fetch_channel_messages(channel_id)
            if not content.strip():
                continue
            doc_id = f"{SourceType.SLACK.value}:{channel_id}"
            documents.append(Document(
                doc_id=doc_id, source=SourceType.SLACK, native_id=channel_id,
                title=f"#{ch.get('name', channel_id)}",
                url=f"slack://channel?id={channel_id}", content=content,
            ))
            grants.append(AccessGrant(doc_id=doc_id, user_ids=self.fetch_channel_members(channel_id)))
        return documents, grants
