"""Private document storage. Local filesystem for development; Supabase Storage when configured.

Files are never served publicly: the API streams them after a family check (local) or hands out a
short-lived signed URL (Supabase).
"""
import time
import uuid
from pathlib import Path

import httpx
import jwt

from .config import get_settings


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, family_id: int, filename: str, data: bytes) -> str:
        safe = "".join(c for c in filename if c.isalnum() or c in "._-")[-80:] or "file"
        rel = f"family_{family_id}/{uuid.uuid4().hex}_{safe}"
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return rel

    def read(self, rel: str) -> bytes:
        return (self.root / rel).read_bytes()

    def signed_url(self, rel: str, document_id: int) -> str:
        s = get_settings()
        token = jwt.encode({"doc": document_id, "path": rel, "exp": int(time.time()) + s.signed_url_ttl_seconds},
                           s.jwt_secret, algorithm="HS256")
        # relative: served through the web app's /api proxy, so it works from any device
        return f"/api/documents/{document_id}/file?token={token}"


class SupabaseStorage:
    def __init__(self):
        s = get_settings()
        self.base = s.supabase_url.rstrip("/") + "/storage/v1"
        self.bucket = s.storage_bucket
        self.headers = {"Authorization": f"Bearer {s.supabase_service_role_key}", "apikey": s.supabase_service_role_key}

    def save(self, family_id: int, filename: str, data: bytes) -> str:
        safe = "".join(c for c in filename if c.isalnum() or c in "._-")[-80:] or "file"
        rel = f"family_{family_id}/{uuid.uuid4().hex}_{safe}"
        r = httpx.post(f"{self.base}/object/{self.bucket}/{rel}", content=data, headers=self.headers, timeout=60)
        r.raise_for_status()
        return rel

    def read(self, rel: str) -> bytes:
        r = httpx.get(f"{self.base}/object/{self.bucket}/{rel}", headers=self.headers, timeout=60)
        r.raise_for_status()
        return r.content

    def signed_url(self, rel: str, document_id: int) -> str:
        s = get_settings()
        r = httpx.post(f"{self.base}/object/sign/{self.bucket}/{rel}", json={"expiresIn": s.signed_url_ttl_seconds},
                       headers=self.headers, timeout=30)
        r.raise_for_status()
        return s.supabase_url.rstrip("/") + "/storage/v1" + r.json()["signedURL"]


class DbStorage:
    """Files kept in Postgres (stored_files table). For serverless hosts such as Vercel, which have no lasting disk."""

    def save(self, family_id: int, filename: str, data: bytes) -> str:
        from .db import SessionLocal
        from .models import StoredFile
        safe = "".join(c for c in filename if c.isalnum() or c in "._-")[-80:] or "file"
        rel = f"family_{family_id}/{uuid.uuid4().hex}_{safe}"
        with SessionLocal() as db:
            db.add(StoredFile(path=rel, family_id=family_id, data=data))
            db.commit()
        return rel

    def read(self, rel: str) -> bytes:
        from .db import SessionLocal
        from .models import StoredFile
        with SessionLocal() as db:
            f = db.get(StoredFile, rel)
            if f is None:
                raise FileNotFoundError(rel)
            return bytes(f.data)

    def signed_url(self, rel: str, document_id: int) -> str:
        s = get_settings()
        token = jwt.encode({"doc": document_id, "path": rel, "exp": int(time.time()) + s.signed_url_ttl_seconds},
                           s.jwt_secret, algorithm="HS256")
        return f"/api/documents/{document_id}/file?token={token}"


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        s = get_settings()
        kind = s.storage
        _storage = (SupabaseStorage() if kind == "supabase" else DbStorage() if kind == "db"
                    else LocalStorage(s.local_storage_dir))
    return _storage
