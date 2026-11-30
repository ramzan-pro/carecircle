"""Family tree as health data (PRD §2.2).

Blood relationships are computed from parent edges only; spouses are kept on the tree but never
count as blood relatives. Degree of relationship: parent/child/sibling = 1st, grandparent/aunt/
uncle/niece/nephew/grandchild = 2nd, cousin = 3rd.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import FamilyMember, MedicalCondition, Relationship, Relative


def mkey(member_id: int) -> str:
    return f"m:{member_id}"


def rkey(relative_id: int) -> str:
    return f"r:{relative_id}"


@dataclass
class Person:
    key: str
    name: str
    gender: str | None
    is_member: bool
    is_living: bool = True


class FamilyGraph:
    def __init__(self, db: Session, family_id: int):
        self.family_id = family_id
        self.people: dict[str, Person] = {}
        for m in db.scalars(select(FamilyMember).where(FamilyMember.family_id == family_id)):
            self.people[mkey(m.id)] = Person(mkey(m.id), m.full_name, (m.gender or "").lower() or None, True)
        for r in db.scalars(select(Relative).where(Relative.family_id == family_id)):
            self.people[rkey(r.id)] = Person(rkey(r.id), r.full_name, (r.gender or "").lower() or None, False, r.is_living)
        self.parents: dict[str, list[str]] = {}
        self.children: dict[str, list[str]] = {}
        self.spouses: dict[str, list[str]] = {}
        self.edges: list[Relationship] = list(db.scalars(select(Relationship).where(Relationship.family_id == family_id)))
        for e in self.edges:
            if e.kind == "parent":
                self.parents.setdefault(e.to_key, []).append(e.from_key)
                self.children.setdefault(e.from_key, []).append(e.to_key)
            elif e.kind == "spouse":
                self.spouses.setdefault(e.from_key, []).append(e.to_key)
                self.spouses.setdefault(e.to_key, []).append(e.from_key)

    def _ancestors(self, key: str) -> dict[str, tuple[int, str | None]]:
        """ancestor -> (distance, first parent on the path) ; includes self at distance 0."""
        out: dict[str, tuple[int, str | None]] = {key: (0, None)}
        q = deque([key])
        while q:
            cur = q.popleft()
            d, via = out[cur]
            for p in self.parents.get(cur, []):
                if p not in out:
                    out[p] = (d + 1, via if via else p)
                    q.append(p)
        return out

    def relation(self, a: str, b: str) -> tuple[int, int, str | None] | None:
        """(up, down, first parent of a on the path) through the closest common ancestor, or None."""
        if a == b:
            return None
        anc_a, anc_b = self._ancestors(a), self._ancestors(b)
        best = None
        for k, (ua, via) in anc_a.items():
            if k in anc_b:
                db_ = anc_b[k][0]
                if best is None or ua + db_ < best[0] + best[1]:
                    best = (ua, db_, via)
        return best

    @staticmethod
    def degree(up: int, down: int) -> int:
        if up == 0:
            return down
        if down == 0:
            return up
        return up + down - 1

    def _g(self, key: str, male: str, female: str, neutral: str) -> str:
        g = self.people[key].gender if key in self.people else None
        return male if g == "male" else female if g == "female" else neutral

    def label(self, a: str, b: str) -> str | None:
        rel = self.relation(a, b)
        if rel is None:
            return None
        up, down, via = rel
        side = ""
        if up >= 2 and via:
            side = self._g(via, "paternal ", "maternal ", "")
        if down == 0:
            if up == 1:
                return self._g(b, "father", "mother", "parent")
            base = self._g(b, "grandfather", "grandmother", "grandparent")
            return side + ("great-" * (up - 2)) + base
        if up == 0:
            if down == 1:
                return self._g(b, "son", "daughter", "child")
            return ("great-" * (down - 2)) + self._g(b, "grandson", "granddaughter", "grandchild")
        if up == 1 and down == 1:
            return self._g(b, "brother", "sister", "sibling")
        if up == 2 and down == 1:
            return side + self._g(b, "uncle", "aunt", "aunt/uncle")
        if up == 1 and down == 2:
            return self._g(b, "nephew", "niece", "niece/nephew")
        if up == 2 and down == 2:
            return side + "cousin"
        return "blood relative"

    def blood_relatives(self, key: str) -> list[tuple[str, str, int]]:
        out = []
        for other in self.people:
            rel = self.relation(key, other)
            if rel is None:
                continue
            out.append((other, self.label(key, other) or "relative", self.degree(rel[0], rel[1])))
        return out


def family_history(db: Session, family_id: int, member_id: int) -> list[dict]:
    """Conditions among blood relatives of a member, with relationship and degree."""
    g = FamilyGraph(db, family_id)
    rels = {k: (lbl, deg) for k, lbl, deg in g.blood_relatives(mkey(member_id))}
    if not rels:
        return []
    conds = db.scalars(select(MedicalCondition).where(
        MedicalCondition.family_id == family_id, MedicalCondition.person_key.in_(list(rels.keys()))))
    out = []
    for c in conds:
        lbl, deg = rels[c.person_key]
        out.append({
            "person_key": c.person_key, "person_name": g.people[c.person_key].name,
            "relationship": lbl, "degree": deg,
            "degree_label": {1: "first-degree", 2: "second-degree", 3: "third-degree"}.get(deg, f"{deg}th-degree"),
            "condition": c.name, "onset_age": c.onset_age, "source": c.source, "condition_id": c.id,
        })
    out.sort(key=lambda x: (x["degree"], x["condition"]))
    return out


def tree_view(db: Session, family_id: int) -> dict:
    g = FamilyGraph(db, family_id)
    conds: dict[str, list[str]] = {}
    for c in db.scalars(select(MedicalCondition).where(MedicalCondition.family_id == family_id)):
        conds.setdefault(c.person_key, []).append(c.name)
    return {
        "people": [{"key": p.key, "name": p.name, "gender": p.gender, "is_member": p.is_member,
                    "is_living": p.is_living, "conditions": conds.get(p.key, [])} for p in g.people.values()],
        "edges": [{"id": e.id, "kind": e.kind, "from": e.from_key, "to": e.to_key} for e in g.edges],
    }
