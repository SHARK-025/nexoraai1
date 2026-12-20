"""Read-only SQLite Database Explorer API (Supabase-style table viewer for judges)."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.config import DB_PATH
from backend.database import db_session

router = APIRouter(prefix="/db", tags=["Database Explorer (Read-Only)"])


class SqlQueryPayload(BaseModel):
    sql: str = Field(..., min_length=6, max_length=1000)


def _list_tables(conn: Any) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name ASC"
    ).fetchall()
    return [str(r[0]) for r in rows]


@router.get("/tables")
def list_db_tables() -> dict[str, Any]:
    with db_session() as conn:
        names = _list_tables(conn)
        tables = []
        for name in names:
            cnt = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            cols = [dict(c)["name"] for c in conn.execute(f'PRAGMA table_info("{name}")').fetchall()]
            tables.append({"name": name, "row_count": cnt, "columns": cols})
    return {
        "engine": "SQLite 3 (WAL mode)",
        "db_file": str(DB_PATH.name),
        "table_count": len(tables),
        "total_rows": sum(t["row_count"] for t in tables),
        "tables": tables,
    }


@router.get("/tables/{table_name}")
def get_table_rows(
    table_name: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    with db_session() as conn:
        valid = _list_tables(conn)
        if table_name not in valid:
            raise HTTPException(status_code=404, detail=f"Table '{table_name}' not found")
        cols = [dict(c)["name"] for c in conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()]
        total = conn.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
        # Order newest first when an obvious timestamp/id column exists
        order_col = None
        for cand in ("updated_at", "created_at", "timestamp", "id"):
            if cand in cols:
                order_col = cand
                break
        order_sql = f'ORDER BY "{order_col}" DESC' if order_col else ""
        rows = conn.execute(
            f'SELECT * FROM "{table_name}" {order_sql} LIMIT ? OFFSET ?',
            (limit, offset),
        ).fetchall()
    return {
        "table": table_name,
        "columns": cols,
        "total_rows": total,
        "rows": [dict(r) for r in rows],
    }


@router.post("/query")
def run_readonly_query(payload: SqlQueryPayload) -> dict[str, Any]:
    sql = payload.sql.strip().rstrip(";")
    if not re.match(r"^(SELECT|PRAGMA|WITH)\b", sql, re.I):
        raise HTTPException(status_code=400, detail="Only read-only SELECT queries are allowed in Database Explorer.")
    if re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|VACUUM)\b", sql, re.I):
        raise HTTPException(status_code=400, detail="Write or schema-modifying SQL statements are blocked for safety.")
    if ";" in sql:
        raise HTTPException(status_code=400, detail="Only a single SQL statement is allowed.")

    with db_session() as conn:
        try:
            cur = conn.execute(sql)
            cols = [d[0] for d in (cur.description or [])]
            raw_rows = cur.fetchmany(200)
            rows = [dict(zip(cols, r)) for r in raw_rows]
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"SQL error: {exc}")
    return {"columns": cols, "row_count": len(rows), "rows": rows}
