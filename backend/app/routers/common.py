from datetime import date, datetime

from sqlalchemy import inspect


def to_dict(obj, exclude: set[str] | None = None) -> dict:
    out = {}
    for c in inspect(obj).mapper.column_attrs:
        if exclude and c.key in exclude:
            continue
        v = getattr(obj, c.key)
        if isinstance(v, (date, datetime)):
            v = v.isoformat()
        out[c.key] = v
    return out


def apply(obj, data: dict, allowed: set[str]) -> None:
    for k, v in data.items():
        if k in allowed:
            setattr(obj, k, v)
