"""Document Intelligence Agent (PRD §4): OCR / parsing, field extraction, confidence, brand→generic mapping."""
from __future__ import annotations

import io
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..llm import LLMError, complete_json
from ..models import FamilyMember, MedicalDocument, MedicineReference
from .base import RunTracker
from .records import flag_against_range, parse_range, _to_float

SYSTEM = """You are the Document Intelligence Agent of a family health records app.
Extract information from ONE medical document (prescription, lab report, imaging report or other).
Rules:
- Copy medicine names and dosage instructions EXACTLY as written. Never add, change or complete instructions.
- Copy lab test names, values, units and the PRINTED reference ranges exactly. Do not interpret results.
- Include a diagnosis ONLY if the clinician explicitly wrote it. Never infer one.
- If something is unreadable or uncertain, give a low confidence (0-1) and add a warning. Use null when absent.
- "warnings" = ONLY things the user must check before saving: unreadable or uncertain medicine names, doses,
  instructions, values, dates, or a patient name that clearly belongs to someone else. Keep each one short.
- "notes" = background facts that need no action (e.g. which form sections are blank, vitals present).
  Do not warn about blank form fields, missing signatures or that a document is a demo/synthetic.
- Never comment on whether the treatment, medicines or diagnosis are appropriate or complete.
- Record handwritten vital signs (BP, pulse, temperature, SpO2, blood sugar, weight) in "vitals".
""" + """
Pakistani / South Asian prescriptions:
- Instructions under each medicine are often handwritten in URDU (Nastaliq). Read them carefully.
  Put the Urdu exactly as written (Urdu script) in "instructions_original" and a faithful English
  translation in "instructions_english". Do not add anything that is not written.
- Common words: گولی/گولیاں tablet(s), کیپسول capsule, چمچ spoon, قطرے drops, صبح morning,
  دوپہر afternoon, شام evening, رات night, سوتے وقت at bedtime, ناشتہ breakfast, کھانے سے پہلے before meals,
  کھانے کے بعد after meals, خالی پیٹ empty stomach, روزانہ daily, دن میں ایک/دو/تین بار once/twice/three times a day,
  دن days, ہفتہ week, ماہ/مہینہ month, ضرورت کے وقت when needed, جاری رکھیں continue, بند کریں stop.
  Urdu digits: ۰۱۲۳۴۵۶۷۸۹ = 0-9.
- Shorthand: "1+0+1" or "1-0-1" = morning + afternoon + night tablets; a circled number next to a medicine is
  usually the number of tablets per dose; a bracket like (۱ ماہ) or (x 1 month) is usually the duration.
- Medicine names are usually Pakistani brand names written by hand (e.g. "Tab. Jentin Met", "Tab. Wilgesic").
  Read them letter by letter; if unsure, give your best reading and list other possible readings.
Return JSON with exactly these keys:
{"document_type": "prescription|lab_report|imaging|other",
 "patient_name": str|null, "doctor_name": str|null, "specialty": str|null, "hospital": str|null,
 "document_date": "YYYY-MM-DD"|null,
 "medications": [{"name_as_written": str, "other_possible_readings": [str], "strength": str|null,
   "instructions_original": str|null, "instructions_english": str|null, "dosage_instructions": str|null,
   "duration": str|null, "confidence": number}],
 "lab_results": [{"test_name": str, "value": str, "unit": str|null, "reference_range": str|null, "confidence": number}],
 "diagnoses": [{"text": str, "confidence": number}],
 "vitals": [{"name": str, "value": str, "unit": str|null}],
 "instructions": str|null, "follow_up_date": "YYYY-MM-DD"|null,
 "overall_confidence": number, "warnings": [str], "notes": [str]}"""

LOCATE_PROMPT = """Find every medicine on this prescription page. For each one return the box that contains the
medicine name AND the handwritten instruction line(s) under or beside it (Urdu included), as fractions of the
page width/height: [x0, y0, x1, y1] with 0,0 = top-left. Make boxes generous rather than tight.
Return JSON: {"medicines": [{"page": int (0-based), "name_guess": str, "box": [number, number, number, number]}]}"""

ZOOM_FMT = ('Return JSON: {"name_as_written": str, "other_possible_readings": [str], "strength": str|null, '
            '"instructions_original": str|null, "instructions_english": str|null, "duration": str|null, '
            '"confidence": number}')

ZOOM_PROMPTS = [
    "This is a ZOOMED crop of ONE medicine from a handwritten Pakistani prescription. Read the medicine name letter "
    "by letter (compare with real Pakistani brand names you know) and the strength. Then read the handwritten Urdu "
    "instruction line word by word: transcribe it in Urdu script exactly, then translate it to English. "
    "A circled number is usually tablets per dose; a bracket is usually the duration.",
    "This is a ZOOMED crop of ONE medicine from a handwritten prescription. Start with the Urdu writing: identify "
    "each word separately (e.g. گولی، صبح، دوپہر، شام، رات، ناشتہ، کھانے کے بعد/پہلے، ماہ، دن، ہفتہ), then write the "
    "full Urdu line and its English translation. Then read the medicine name and strength again, independently.",
]


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages[:10])
    except Exception:
        return ""


def _pdf_images(data: bytes, max_pages: int = 3) -> list[tuple[str, bytes]]:
    import pypdfium2 as pdfium
    out = []
    pdf = pdfium.PdfDocument(data)
    for i in range(min(len(pdf), max_pages)):
        img = pdf[i].render(scale=2).to_pil()
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        out.append(("image/jpeg", buf.getvalue()))
    return out


def _shrink_image(data: bytes, mime: str) -> tuple[str, bytes]:
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        img.thumbnail((2000, 2000))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        return "image/jpeg", buf.getvalue()
    except Exception:
        return mime, data


# ---------------------------------------------------------------- offline (mock) parser
_LAB_LINE = re.compile(
    r"^\s*(?P<name>[A-Za-z][A-Za-z0-9 ()/,\-\.]+?)\s*[:\|]\s*(?P<value>[<>]?\s*-?\d+(?:\.\d+)?)\s*(?P<unit>[A-Za-zµ/%\.\d\^]+)?\s*"
    r"(?:\(?\s*(?:ref(?:erence)?(?: range)?\s*[:\-]?\s*)(?P<ref>[^)]+)\)?)?\s*$", re.I)
_RX_LINE = re.compile(r"^\s*(?:rx|\d+[\.\)])\s*[:\-]?\s*(?P<name>[A-Za-z][A-Za-z\- ]+?)\s+(?P<strength>\d+(?:\.\d+)?\s?(?:mg|mcg|g|ml|iu))\b\s*[-–:]?\s*(?P<instr>.*)$", re.I)


def mock_extract(text: str, filename: str) -> dict:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    low = text.lower()
    doc_type = "prescription" if ("rx" in low or "prescription" in low) else "lab_report" if (
        "report" in low or "reference" in low or "ref" in low) else "other"
    out = {"document_type": doc_type, "patient_name": None, "doctor_name": None, "specialty": None, "hospital": None,
           "document_date": None, "medications": [], "lab_results": [], "diagnoses": [], "instructions": None,
           "follow_up_date": None, "overall_confidence": 0.8,
           "warnings": ["Offline mock extraction (no AI key configured). Please check every field."]}
    for l in lines:
        k, _, v = l.partition(":")
        key = k.strip().lower()
        v = v.strip()
        if key in ("patient", "patient name", "name"):
            out["patient_name"] = v
        elif key in ("doctor", "dr", "consultant", "referred by"):
            out["doctor_name"] = v
        elif key == "specialty":
            out["specialty"] = v
        elif key in ("hospital", "clinic", "lab", "laboratory"):
            out["hospital"] = v
        elif key in ("date", "report date", "visit date"):
            out["document_date"] = v[:10]
        elif key in ("diagnosis", "dx"):
            out["diagnoses"].append({"text": v, "confidence": 0.85})
        elif key in ("advice", "instructions"):
            out["instructions"] = v
        elif key in ("follow-up", "follow up", "followup", "next visit"):
            out["follow_up_date"] = v[:10]
        else:
            m = _RX_LINE.match(l)
            if m:
                out["medications"].append({"name_as_written": m.group("name").strip(), "strength": m.group("strength"),
                                           "dosage_instructions": m.group("instr").strip() or None, "duration": None,
                                           "confidence": 0.85})
                continue
            m = _LAB_LINE.match(l)
            if m and key not in ("phone", "age", "mrn", "id"):
                out["lab_results"].append({"test_name": m.group("name").strip(), "value": m.group("value").replace(" ", ""),
                                           "unit": m.group("unit"), "reference_range": (m.group("ref") or "").strip() or None,
                                           "confidence": 0.85})
    if out["medications"] and not out["lab_results"]:
        out["document_type"] = "prescription"
    elif out["lab_results"] and not out["medications"]:
        out["document_type"] = "lab_report"
    if not out["medications"] and not out["lab_results"]:
        out["overall_confidence"] = 0.2
        out["warnings"].append("Nothing could be read automatically. Enter the details by hand.")
    return out


class DocumentIntelligenceAgent:
    name = "document_intelligence"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t

    def extract(self, doc: MedicalDocument, data: bytes, member: FamilyMember) -> dict:
        text, images = "", []
        if doc.mime_type == "application/pdf":
            text = _pdf_text(data)
            self.t.tool("pdf.extract_text", {"document_id": doc.id}, f"{len(text)} chars")
            if len(text.strip()) < 80:
                images = _pdf_images(data)
                self.t.tool("pdf.render_pages", {"document_id": doc.id}, f"{len(images)} page images (scanned PDF)")
        elif doc.mime_type.startswith("image/"):
            images = [_shrink_image(data, doc.mime_type)]
            self.t.tool("image.prepare", {"document_id": doc.id}, "1 image")
        else:
            text = data.decode("utf-8", errors="ignore")

        user = (f"Family member this document was uploaded for: {member.full_name}.\n"
                f"File name: {doc.filename}\n\n"
                + (f"Document text:\n{text[:15000]}" if text.strip() else "The document is provided as image(s)."))
        result = complete_json("document", SYSTEM, user, self.t, mock=lambda: mock_extract(text, doc.filename),
                               images=images or None, max_tokens=8000)
        result["medications"] = result.get("medications") or []
        s = get_settings()
        # Handwritten medicines are read DOC_READ_PASSES times in total and the readings are compared.
        # With DOC_ZOOM_HANDWRITING the extra readings use high-resolution crops of each medicine.
        n_extra = max(0, s.doc_read_passes - 1)
        if result["medications"] and s.llm_enabled and n_extra and images:
            extra = self._zoom_reread(doc, data, images, user, n_extra) if s.doc_zoom_handwriting else []
            if not extra:
                extra = self._reread_medicines(user, images, n_extra)
            result["medications"] = self._consensus(result["medications"], extra, result.setdefault("warnings", []))
        return self.post_process(result, member)

    # ------------------------------------------------------------------ zoomed re-reading
    def _hi_res_pages(self, doc: MedicalDocument, data: bytes, max_pages: int = 3):
        from PIL import Image
        if doc.mime_type == "application/pdf":
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(data)
            return [pdf[i].render(scale=get_settings().doc_zoom_render_scale).to_pil().convert("RGB")
                    for i in range(min(len(pdf), max_pages))]
        return [Image.open(io.BytesIO(data)).convert("RGB")]

    def _zoom_reread(self, doc: MedicalDocument, data: bytes, images, user: str, n: int) -> list[list[dict]]:
        try:
            loc = complete_json("document", "You locate regions on medical documents.", LOCATE_PROMPT, self.t,
                                mock=lambda: {"medicines": []}, images=images, max_tokens=1500)
            boxes = [b for b in (loc.get("medicines") or []) if isinstance(b.get("box"), list) and len(b["box"]) == 4]
        except (LLMError, ValueError, TypeError) as e:
            self.t.tool("medicine_regions.locate", {}, f"failed: {e}")
            return []
        if not boxes:
            self.t.tool("medicine_regions.locate", {}, "no regions found")
            return []
        pages = self._hi_res_pages(doc, data)
        crops: list[tuple[str, bytes]] = []
        for b in boxes:
            page = pages[min(int(b.get("page") or 0), len(pages) - 1)]
            w, h = page.size
            x0, y0, x1, y1 = [float(v) for v in b["box"]]
            if max(x0, y0, x1, y1) > 1.5:  # model answered in pixels/percent instead of fractions
                scale = 100.0 if max(x0, y0, x1, y1) <= 100 else max(x1, y1)
                x0, y0, x1, y1 = x0 / scale, y0 / scale, x1 / scale, y1 / scale
            pad_x, pad_y = 0.04, 0.025
            box = (max(0, int((min(x0, x1) - pad_x) * w)), max(0, int((min(y0, y1) - pad_y) * h)),
                   min(w, int((max(x0, x1) + pad_x) * w)), min(h, int((max(y0, y1) + pad_y) * h)))
            if box[2] - box[0] < 40 or box[3] - box[1] < 20:
                continue
            crop = page.crop(box)
            crop.thumbnail((2000, 2000))
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=92)
            crops.append(("image/jpeg", buf.getvalue()))
        self.t.tool("medicine_regions.locate_and_crop", {"medicines": len(boxes)},
                    f"{len(crops)} high-resolution crops")
        if not crops:
            return []

        def read(job):
            prompt, crop = job
            try:
                r = complete_json("document", SYSTEM, f"{prompt}\n{ZOOM_FMT}", self.t,
                                  mock=lambda: {}, images=[crop], max_tokens=1500)
                return r if isinstance(r, dict) and r.get("name_as_written") else None
            except (LLMError, ValueError, TypeError):
                return None
        jobs = [(ZOOM_PROMPTS[p % len(ZOOM_PROMPTS)], c) for p in range(n) for c in crops]
        with ThreadPoolExecutor(max_workers=min(6, len(jobs))) as ex:
            results = list(ex.map(read, jobs))
        passes = [[r for r in results[p * len(crops):(p + 1) * len(crops)] if r] for p in range(n)]
        self.t.tool("medicine_names.zoom_reread", {"passes": n, "crops": len(crops)},
                    [[m.get("name_as_written") for m in p] for p in passes])
        return passes if any(passes) else []

    # ------------------------------------------------------------------ medicine name checking
    def _reread_medicines(self, user: str, images, n: int = 2) -> list[list[dict]]:
        passes = [
            "Read ONLY the medicines on this prescription. Go letter by letter through each handwritten medicine "
            "name and compare it with real Pakistani brand names you know; give the most likely spelling plus other "
            "possible readings. Then read the Urdu instruction line under each medicine word by word.",
            "Read ONLY the medicines on this prescription, starting with the Urdu instruction line under each "
            "medicine (transcribe it in Urdu script, then translate), then read the medicine name and strength "
            "again carefully, independently of any earlier reading.",
        ]
        fmt = ('Return JSON: {"medications": [{"name_as_written": str, "other_possible_readings": [str], '
               '"strength": str|null, "instructions_original": str|null, "instructions_english": str|null, '
               '"duration": str|null, "confidence": number}]} in the order they appear.')
        out: list[list[dict]] = []

        def one(prompt: str):
            try:
                r = complete_json("document", SYSTEM, f"{user}\n\nTASK: {prompt}\n{fmt}", self.t,
                                  mock=lambda: {"medications": []}, images=images or None, max_tokens=4000)
                return r.get("medications") or []
            except LLMError:
                return []
        prompts = [passes[i % len(passes)] for i in range(n)]
        with ThreadPoolExecutor(max_workers=max(1, min(4, n))) as ex:
            out = list(ex.map(one, prompts))
        self.t.tool("medicine_names.reread", {"passes": len(passes) + 1},
                    [[m.get("name_as_written") for m in p] for p in out])
        return out

    def _consensus(self, base: list[dict], extra: list[list[dict]], warnings: list[str]) -> list[dict]:
        brands = self._brand_index()
        for i, m in enumerate(base):
            readings = [m.get("name_as_written") or ""]
            alts = list(m.get("other_possible_readings") or [])
            candidates = [m]  # every reading of this medicine, incl. zoomed crops
            for p in extra:
                match = _align(m, p, i)
                if match:
                    readings.append(match.get("name_as_written") or "")
                    alts += match.get("other_possible_readings") or []
                    candidates.append(match)
            # instruction line: prefer the reading with the most legible content and highest confidence
            def legibility(c: dict) -> float:
                e = (c.get("instructions_english") or "")
                unclear = any(w in e.lower() for w in ("unclear", "illegible", "not readable", "…", "..."))
                return float(c.get("confidence") or 0) + (0 if unclear else 0.5) + min(len(e), 60) / 200
            # group similar instruction readings; the biggest group wins, legibility breaks ties
            legible = [c for c in candidates if c.get("instructions_english")]
            groups: list[list[dict]] = []
            for c in legible:
                e = c["instructions_english"].strip().lower()
                for g in groups:
                    if SequenceMatcher(None, g[0]["instructions_english"].strip().lower(), e).ratio() >= 0.7:
                        g.append(c)
                        break
                else:
                    groups.append([c])
            if groups:
                top_group = max(groups, key=lambda g: (len(g), max(legibility(c) for c in g)))
                best = max(top_group, key=legibility)
                m["instruction_agreement"] = f"{len(top_group)}/{len(candidates)}"
            else:
                best = m
                m["instruction_agreement"] = f"0/{len(candidates)}"
            for k in ("instructions_original", "instructions_english", "duration"):
                if best.get(k):
                    m[k] = best[k]
            if not m.get("strength"):
                m["strength"] = next((c.get("strength") for c in candidates if c.get("strength")), None)
            m["instruction_readings"] = [{"urdu": c.get("instructions_original"), "english": c.get("instructions_english"),
                                          "duration": c.get("duration")} for c in candidates if c.get("instructions_english")]
            instr = [c.get("instructions_english") for c in candidates]
            norm = [_norm_name(r) for r in readings if r]
            top = Counter(norm).most_common(1)[0] if norm else ("", 0)
            if top[1] * 2 > len(readings) and _norm_name(m.get("name_as_written")) != top[0]:
                # the majority of readings disagree with the first one: use the majority reading
                m["name_as_written"] = next(r for r in readings if _norm_name(r) == top[0])
            # match every reading (and alternative) against the medicine reference list
            votes: Counter = Counter()
            best_score: dict[str, float] = {}
            for cand in readings + alts:
                b, score = _best_brand(cand, brands)
                if b:
                    if cand in readings:
                        votes[b] += 1
                    best_score[b] = max(best_score.get(b, 0), score)
            ref = None
            if best_score:
                b = max(best_score, key=lambda k: (votes[k], best_score[k]))
                if votes[b] >= 1 and best_score[b] >= 0.75:
                    row = brands[b]
                    ref = {"brand": row.brand_name, "generic": row.generic_name, "drug_class": row.drug_class,
                           "score": round(best_score[b], 2), "readings_supporting": votes[b]}
            m["name_readings"] = readings
            m["other_possible_readings"] = sorted({a for a in alts if a and _norm_name(a) not in norm})[:5]
            m["name_agreement"] = f"{top[1]}/{len(readings)}"
            m["reference_match"] = ref
            if top[1] == len(readings) and (ref is None or ref["score"] >= 0.9):
                m["name_check"] = "consistent"
            elif ref and ref["readings_supporting"] >= 2:
                m["name_check"] = "matched_reference"
            else:
                m["name_check"] = "uncertain"
            if ref:
                m["suggested_name"] = ref["brand"]
            agreed = int(m["instruction_agreement"].split("/")[0])
            m["instruction_readings_agree"] = agreed * 2 > len(candidates)  # majority
            instr_norm = set() if m["instruction_readings_agree"] else {"x", "y"}
            if m["name_check"] == "uncertain":
                warnings.append(f"Medicine {i + 1} was read differently each time ({', '.join(dict.fromkeys(r for r in readings if r))}). "
                                "Please compare it with the original.")
            elif ref and _norm_name(ref["brand"]) != top[0]:
                warnings.append(f"Medicine {i + 1}: handwriting reads like '{readings[0]}', which matches the known brand "
                                f"'{ref['brand']}' ({ref['generic']}). Please confirm.")
            if len(instr_norm) > 1:
                warnings.append(f"Medicine {i + 1}: the instruction line was read differently each time "
                                f"({m['instruction_agreement']} readings agree). Please check it against the original.")
        # all names read the same every time and match the medicine list: drop generic "names may be misread" remarks
        if base and all(m["name_check"] in ("consistent", "matched_reference") for m in base):
            warnings[:] = [w for w in warnings if not re.search(r"(medicine )?names?\b.*(misread|may be wrong|uncertain|"
                                                                r"handwritten and)", w, re.I)]
        self.t.tool("medicine_names.consensus", {},
                    [{"reading": m.get("name_as_written"), "check": m["name_check"], "agreement": m["name_agreement"],
                      "reference": (m["reference_match"] or {}).get("brand")} for m in base])
        return base

    def _brand_index(self) -> dict[str, MedicineReference]:
        return {_norm_name(r.brand_name): r for r in self.db.scalars(select(MedicineReference))}

    def post_process(self, r: dict, member: FamilyMember) -> dict:
        r.setdefault("warnings", [])
        for k in ("medications", "lab_results", "diagnoses"):
            r[k] = r.get(k) or []
        # brand → generic mapping via master data (tool, not the model)
        for m in r["medications"]:
            ref = m.get("reference_match")
            if ref:
                generic, cls = ref["generic"], ref["drug_class"]
                self.t.tool("medicine_reference.lookup", {"name": m.get("name_as_written")},
                            f"{ref['brand']} → {generic} (match {ref['score']})")
            else:
                generic, cls = self.map_generic(m.get("name_as_written", ""))
            m["generic_name"] = generic
            m["drug_class"] = cls
            m["generic_confirmed"] = False
            # dosage_instructions keeps the text as written; the English translation is shown next to it
            if not m.get("dosage_instructions"):
                m["dosage_instructions"] = m.get("instructions_original") or m.get("instructions_english")
        # flag against PRINTED reference range only
        for lr in r["lab_results"]:
            low, high = parse_range(lr.get("reference_range"))
            lr["flag"] = flag_against_range(_to_float(lr.get("value")), low, high)
            if not lr.get("unit") or not lr.get("reference_range"):
                lr["needs_attention"] = "Unit or reference range missing — result will not be interpreted"
        r["notes"] = list(r.get("notes") or [])
        r["vitals"] = [v for v in (r.get("vitals") or []) if isinstance(v, dict) and v.get("name") and v.get("value")]
        # patient name check: any shared name part counts as a match ("Ahmed" ~ "Muhammad Ahmed Khan")
        pn_tokens = set(re.findall(r"[a-z]+", (r.get("patient_name") or "").lower()))
        member_tokens = set(re.findall(r"[a-z]+", member.full_name.lower()))
        name_ok = not pn_tokens or bool(pn_tokens & member_tokens) or any(
            SequenceMatcher(None, a, b).ratio() >= 0.8 for a in pn_tokens for b in member_tokens)
        r["patient_name_matches"] = name_ok
        # the model is told to warn only about real problems; drop its patient-name / demo remarks and use our check
        r["warnings"] = [w for w in r["warnings"] if not re.search(r"patient name|synthetic|demo", w, re.I)]
        if not name_ok:
            r["warnings"].insert(0, f"The patient name on the document ('{r['patient_name']}') does not look like "
                                    f"{member.full_name}. Check this document belongs to the right person.")
        elif r.get("patient_name") and r["patient_name"].strip().lower() != member.full_name.lower():
            r["notes"].append(f"Patient name on the document: '{r['patient_name']}' (matches {member.full_name}).")
        # de-duplicate, keep order
        r["warnings"] = list(dict.fromkeys(w.strip() for w in r["warnings"] if w and w.strip()))
        r["notes"] = list(dict.fromkeys(n.strip() for n in r["notes"] if n and n.strip()))
        self.t.tool("extraction.post_process", {},
                    f"{len(r['medications'])} medicines, {len(r['lab_results'])} lab results, {len(r['diagnoses'])} diagnoses")
        return r

    def map_generic(self, name: str) -> tuple[str | None, str | None]:
        n = _norm_name(name)
        if not n:
            return None, None
        brands = self._brand_index()
        b, score = _best_brand(name, brands, cutoff=0.85)
        if b:
            row = brands[b]
            self.t.tool("medicine_reference.lookup", {"name": name}, f"{row.brand_name} → {row.generic_name} (match {score:.2f})")
            return row.generic_name, row.drug_class
        first = n.split()[0]
        row = self.db.scalar(select(MedicineReference).where(func.lower(MedicineReference.generic_name).in_([n, first])))
        if row:
            return row.generic_name, row.drug_class
        self.t.tool("medicine_reference.lookup", {"name": name}, "not found — user to confirm generic name")
        return None, None


# ---------------------------------------------------------------- name matching helpers
_FORM_PREFIX = re.compile(r"^\s*(tab|tabs|tablet|cap|caps|capsule|syp|syrup|susp|inj|injection|drops?|cr|oint)\b\.?\s*", re.I)


def _norm_name(name: str | None) -> str:
    """'Tab. Jentin-Met (50/500)' -> 'jentin met'."""
    s = _FORM_PREFIX.sub("", (name or "").strip())
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\b\d+(\.\d+)?\s*(mg|mcg|g|ml|iu)?\b(/\d+(\.\d+)?\s*(mg|mcg|g|ml)?)?", " ", s, flags=re.I)
    s = re.sub(r"[^a-z ]", " ", s.lower().replace("-", " "))
    return " ".join(s.split())


def _best_brand(name: str | None, brands: dict, cutoff: float = 0.75) -> tuple[str | None, float]:
    n = _norm_name(name)
    if not n:
        return None, 0.0
    best, score = None, 0.0
    for key in brands:
        s = SequenceMatcher(None, n, key).ratio()
        # also compare without spaces ("jentinmet" vs "jentin met")
        s = max(s, SequenceMatcher(None, n.replace(" ", ""), key.replace(" ", "")).ratio())
        if s > score:
            best, score = key, s
    return (best, score) if score >= cutoff else (None, score)


def _align(m: dict, others: list[dict], idx: int) -> dict | None:
    """Find the same medicine in another reading: by name similarity, else by position."""
    n = _norm_name(m.get("name_as_written"))
    best, score = None, 0.0
    for o in others:
        s = SequenceMatcher(None, n, _norm_name(o.get("name_as_written"))).ratio()
        if s > score:
            best, score = o, s
    if best is not None and score >= 0.5:
        return best
    return others[idx] if idx < len(others) else None
