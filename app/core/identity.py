"""Google Drive identifies users by email; Slack identifies them by an internal user
ID (e.g. "U0123ABC"). The permission model in permissions.py needs ONE user_id space
so "can Alice see this Slack channel AND this Drive file" is a single lookup, not two
separate systems the caller has to reconcile. This is a real, non-obvious integration
problem for any multi-source permission system — most real products solve it with a
directory/SSO integration (Okta, Google Workspace directory); this project solves it
with a small explicit mapping table, which is the honest, right-sized solution for a
two-connector v1."""
from __future__ import annotations
import yaml


class IdentityMap:
    """Loaded from a YAML file mapping each person's canonical identity (their email)
    to their Slack user ID. See eval/identity_map.yaml for the format."""

    def __init__(self, mapping_path: str):
        with open(mapping_path) as f:
            raw = yaml.safe_load(f) or {}
        self._email_to_slack: dict[str, str] = {}
        self._slack_to_email: dict[str, str] = {}
        for entry in raw.get("users", []):
            email = entry["email"].lower()
            slack_id = entry.get("slack_user_id")
            if slack_id:
                self._email_to_slack[email] = slack_id
                self._slack_to_email[slack_id] = email

    def canonical_id(self, raw_id: str) -> str:
        """Normalizes any known identifier (email or Slack user ID) to the canonical
        email-based user_id used everywhere else in the system."""
        raw_id_lower = raw_id.lower()
        if raw_id_lower in self._email_to_slack or "@" in raw_id:
            return raw_id_lower
        return self._slack_to_email.get(raw_id, raw_id)

    def normalize_grant_ids(self, raw_ids: set[str]) -> set[str]:
        return {self.canonical_id(rid) for rid in raw_ids}
