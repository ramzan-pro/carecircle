"""Document upload, AI extraction, user verification (PRD §3.1, §4)."""
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal, get_db
from ..models import DoctorVisit, ExtractedMedicalData, MedicalDocument, User
from ..ratelimit import ai_limit
from ..security import audit, current_user, get_member, owned
from ..storage import get_storage
from ..workflows import run_extract_document, run_verify_document
from .common import to_dict

router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED = {"application/pdf", "image/jpeg", "image/png", "image/webp", "text/plain"}
MAX_BYTES = 15 * 1024 * 1024


def _extract_bg(doc_id: int) -> None:
    db = SessionLocal()
    try:
        doc = db.get(MedicalDocument, doc_id)
        if doc:
            run_extract_document(db, doc)
    finally:
        db.close()


def _schedule_extract(background: BackgroundTasks, doc_id: int) -> None:
    """Server: read the document after responding. Serverless (Vercel): read it now, inside this request."""
    if get_settings().serverless:
        _extract_bg(doc_id)
    else:
        background.add_task(_extract_bg, doc_id)


def _doc_out(db: Session, d: MedicalDocument) -> dict:
    out = to_dict(d, exclude={"storage_path"})
    ext = db.scalar(select(ExtractedMedicalData).where(ExtractedMedicalData.document_id == d.id)
                    .order_by(ExtractedMedicalData.id.desc()))
    out["extraction"] = to_dict(ext) if ext else None
    return out


@router.post("")
async def upload(background: BackgroundTasks, member_id: int = Form(...), visit_id: int | None = Form(None),
                 file: UploadFile = File(...), user: User = Depends(ai_limit), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    if visit_id:
        v = owned(db.get(DoctorVisit, visit_id), user, "Visit")
        if v.member_id != m.id:
            raise HTTPException(400, "Visit belongs to another member")
    mime = (file.content_type or "").lower()
    if mime not in ALLOWED:
        raise HTTPException(400, "Upload a PDF, JPG, PNG or WEBP file")
    data = await file.read()
    limit = get_settings().upload_limit_mb
    if len(data) > limit * 1024 * 1024:
        raise HTTPException(400, f"File is larger than {limit} MB. Please upload a smaller photo or PDF.")
    path = get_storage().save(user.family_id, file.filename or "document", data)
    doc = MedicalDocument(family_id=user.family_id, member_id=m.id, visit_id=visit_id, filename=file.filename or "document",
                          storage_path=path, mime_type=mime, size_bytes=len(data), status="extracting",
                          is_synthetic=m.is_synthetic)
    db.add(doc)
    db.flush()
    audit(db, user, "upload", "document", doc.id, {"member_id": m.id, "mime": mime})
    db.commit()
    _schedule_extract(background, doc.id)
    return _doc_out(db, doc)


@router.get("/samples")
def samples(user: User = Depends(current_user)):
    """Synthetic sample documents anyone can try (no personal data)."""
    from ..seed import SAMPLE_DOCUMENTS
    return [{"name": n, "label": label, "suggested_member": who} for n, (label, who) in SAMPLE_DOCUMENTS.items()]


@router.post("/sample")
def upload_sample(body: dict, background: BackgroundTasks, user: User = Depends(ai_limit), db: Session = Depends(get_db)):
    """Upload one of the synthetic sample documents for a member, exactly like a real upload."""
    from ..seed import DEMO_DOCS_DIR, SAMPLE_DOCUMENTS, make_demo_documents
    name = str(body.get("name", ""))
    if name not in SAMPLE_DOCUMENTS:
        raise HTTPException(400, "Unknown sample document")
    m = get_member(db, user, int(body.get("member_id", 0)))
    path = DEMO_DOCS_DIR / name
    if not path.exists():
        make_demo_documents()
    data = path.read_bytes()
    stored = get_storage().save(user.family_id, name, data)
    doc = MedicalDocument(family_id=user.family_id, member_id=m.id, filename=name, storage_path=stored,
                          mime_type="application/pdf", size_bytes=len(data), status="extracting", is_synthetic=True)
    db.add(doc)
    db.flush()
    audit(db, user, "upload_sample", "document", doc.id, {"member_id": m.id})
    db.commit()
    _schedule_extract(background, doc.id)
    return _doc_out(db, doc)


@router.get("")
def list_docs(member_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(MedicalDocument).where(MedicalDocument.family_id == user.family_id)
    if member_id:
        q = q.where(MedicalDocument.member_id == member_id)
    return [_doc_out(db, d) for d in db.scalars(q.order_by(MedicalDocument.uploaded_at.desc()))]


@router.get("/{doc_id}")
def get_doc(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = owned(db.get(MedicalDocument, doc_id), user, "Document")
    out = _doc_out(db, d)
    out["file_url"] = get_storage().signed_url(d.storage_path, d.id)
    return out


@router.post("/{doc_id}/extract")
def re_extract(doc_id: int, background: BackgroundTasks, user: User = Depends(ai_limit), db: Session = Depends(get_db)):
    d = owned(db.get(MedicalDocument, doc_id), user, "Document")
    d.status = "extracting"
    db.commit()
    _schedule_extract(background, d.id)
    return {"ok": True}


@router.post("/{doc_id}/verify")
def verify(doc_id: int, body: dict, user: User = Depends(ai_limit), db: Session = Depends(get_db)):
    """User confirms or corrects the extraction. Only verified data reaches the medical history."""
    d = owned(db.get(MedicalDocument, doc_id), user, "Document")
    ext = db.scalar(select(ExtractedMedicalData).where(ExtractedMedicalData.document_id == d.id)
                    .order_by(ExtractedMedicalData.id.desc()))
    if ext is None or ext.status == "verified":
        raise HTTPException(400, "Nothing to verify for this document")
    if body.get("member_id") and int(body["member_id"]) != d.member_id:
        get_member(db, user, int(body["member_id"]))
        d.member_id = int(body["member_id"])
    audit(db, user, "verify", "document", d.id, {"corrected": body != ext.payload})
    db.commit()
    return run_verify_document(db, d, ext, body)


@router.post("/{doc_id}/reject")
def reject(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = owned(db.get(MedicalDocument, doc_id), user, "Document")
    for e in db.scalars(select(ExtractedMedicalData).where(ExtractedMedicalData.document_id == d.id)):
        e.status = "rejected"
    d.status = "failed"
    db.commit()
    return {"ok": True}


@router.get("/{doc_id}/file")
def download(doc_id: int, token: str, db: Session = Depends(get_db)):
    """Short-lived signed link (local storage). The token is bound to this document."""
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(403, "Link expired")
    d = db.get(MedicalDocument, doc_id)
    if d is None or data.get("doc") != doc_id or data.get("path") != d.storage_path:
        raise HTTPException(403, "Invalid link")
    audit(db, None, "download", "document", d.id, family_id=d.family_id)
    db.commit()
    return Response(get_storage().read(d.storage_path), media_type=d.mime_type,
                    headers={"Content-Disposition": f'inline; filename="{d.filename}"', "Cache-Control": "no-store"})
