"""Google Drive connector: pulls document content AND, separately, who currently has
access to each document (the permissions list) — these are two distinct API calls on
purpose, because content and permissions are synced on different schedules
(see app/core/permission_sync.py) and conflating them is how naive RAG pipelines end
up with stale access data."""
from __future__ import annotations
import io
import os

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from app.core.permissions import AccessGrant, Document, SourceType

SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]

TOKEN_PATH = "google_drive_token.json"
EXPORTABLE_MIME_MAP = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
}


def get_credentials(client_secret_path: str) -> Credentials:
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            from google.auth.transport.requests import Request
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secret_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())
    return creds


class GoogleDriveConnector:
    def __init__(self, client_secret_path: str):
        creds = get_credentials(client_secret_path)
        self.service = build("drive", "v3", credentials=creds)

    def list_files(self, folder_id: str | None = None, page_size: int = 50) -> list[dict]:
        query = "trashed = false"
        if folder_id:
            query += f" and '{folder_id}' in parents"
        results = self.service.files().list(
            q=query, pageSize=page_size,
            fields="files(id, name, mimeType, webViewLink)",
        ).execute()
        return results.get("files", [])

    def fetch_content(self, file_id: str, mime_type: str) -> str:
        export_mime = EXPORTABLE_MIME_MAP.get(mime_type)
        try:
            if export_mime:
                request = self.service.files().export_media(fileId=file_id, mimeType=export_mime)
            else:
                request = self.service.files().get_media(fileId=file_id)
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            return buf.getvalue().decode("utf-8", errors="ignore")
        except Exception:
            return ""

    def fetch_permissions(self, file_id: str) -> set[str]:
        """Returns the set of user emails with at least read access to this file —
        this is the call that must be re-run on every permission sync, independent of
        whether the file's content changed at all."""
        perms = self.service.permissions().list(
            fileId=file_id, fields="permissions(id, type, emailAddress, role)"
        ).execute().get("permissions", [])

        emails = set()
        for p in perms:
            if p.get("type") == "user" and p.get("emailAddress"):
                emails.add(p["emailAddress"].lower())
            elif p.get("type") == "anyone":
                emails.add("*")  # sentinel: anyone-with-link / public
        return emails

    def sync(self, folder_id: str | None = None) -> tuple[list[Document], list[AccessGrant]]:
        documents, grants = [], []
        for f in self.list_files(folder_id):
            doc_id = f"{SourceType.GOOGLE_DRIVE.value}:{f['id']}"
            content = self.fetch_content(f["id"], f.get("mimeType", ""))
            if not content.strip():
                continue
            documents.append(Document(
                doc_id=doc_id, source=SourceType.GOOGLE_DRIVE, native_id=f["id"],
                title=f.get("name", "untitled"), url=f.get("webViewLink", ""), content=content,
            ))
            grants.append(AccessGrant(doc_id=doc_id, user_ids=self.fetch_permissions(f["id"])))
        return documents, grants
