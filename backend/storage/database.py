"""
Database engine + session factory. LinkSim runs on PostgreSQL only: the
address comes from the DATABASE_URL environment variable (.env), e.g.
postgresql+psycopg://linksim:<password>@127.0.0.1:5432/linksim
The desktop build starts its own private PostgreSQL and sets it
(packaging/desktop_launcher.py).
"""
import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator

from .models import Base

DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. Add your PostgreSQL address to .env, e.g. "
                       "DATABASE_URL=postgresql+psycopg://linksim:<password>@127.0.0.1:5432/linksim")
if not DATABASE_URL.startswith(("postgresql://", "postgresql+")):
    raise RuntimeError("DATABASE_URL must be a PostgreSQL address (postgresql+psycopg://...). "
                       "Fix it in .env.")

engine = create_engine(DATABASE_URL, pool_pre_ping=True, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """Create all tables (idempotent — safe to call on every startup)."""
    Base.metadata.create_all(bind=engine)
    _migrate_users_table()
    _migrate_station_stats_table()
    _migrate_scenarios_table()
    _migrate_mu_to_fe()


# MU (Mobile Unit) was renamed to FE throughout the code. Scenarios saved before
# the rename still hold the old keys/values in their stations_data JSON, so this
# one-time pass rewrites them in place. Idempotent: once a scenario has no MU
# tokens left it is skipped. Keys/values that must change, old -> new:
_MU_FE_KEYS = {
    "MU Table": "FE Table",
    "MU Strategy": "FE Strategy",
    "MU Priorities": "FE Priorities",
    "MU Percentages": "FE Percentages",
    "muTypeRows": "feTypeRows",
    "mainMuFromPredecessor": "mainFeFromPredecessor",
    "mainMuDefault": "mainFeDefault",
    "mainMuToSuccessor": "mainFeToSuccessor",
    "exitingMu": "exitingFe",
    "mu": "fe",  # product-name field inside FE Table / feTypeRows rows
    # canvas_layout node-data camelCase forms (the saved drawing):
    "muTable": "feTable",
    "muStrategy": "feStrategy",
    "muPriorities": "fePriorities",
    "muPercentages": "fePercentages",
}
_MU_FE_VALUES = {
    "attach_mus": "attach_fes",
    "delete_mus": "delete_fes",
    "detach_mu": "detach_fe",
    "mu_types": "fe_types",
    "fillup_main_mu": "fillup_main_fe",
    "depends_on_main_mu": "depends_on_main_fe",
}


def _rewrite_mu_fe(obj):
    """Recursively rename MU keys/values to FE. Returns (new_obj, changed)."""
    changed = False
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            new_k = _MU_FE_KEYS.get(k, k)
            if new_k != k:
                changed = True
            new_v, c = _rewrite_mu_fe(v)
            changed = changed or c
            out[new_k] = new_v
        return out, changed
    if isinstance(obj, list):
        out_list = []
        for item in obj:
            new_item, c = _rewrite_mu_fe(item)
            changed = changed or c
            out_list.append(new_item)
        return out_list, changed
    if isinstance(obj, str) and obj in _MU_FE_VALUES:
        return _MU_FE_VALUES[obj], True
    return obj, changed


def _migrate_mu_to_fe():
    """Rewrite MU->FE tokens inside every scenario's stations_data JSON."""
    import json

    inspector = inspect(engine)
    if "scenarios" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("scenarios")}
    has_layout = "canvas_layout" in cols
    select_cols = "id, stations_data" + (", canvas_layout" if has_layout else "")
    with engine.begin() as conn:
        rows = conn.execute(text(f"SELECT {select_cols} FROM scenarios")).fetchall()
        for row in rows:
            sid, stations = row[0], row[1]
            layout = row[2] if has_layout else None
            sets, params = [], {"i": sid}

            if stations is not None:
                data = stations if isinstance(stations, (dict, list)) else json.loads(stations)
                new_data, changed = _rewrite_mu_fe(data)
                if changed:
                    sets.append("stations_data = :d")
                    params["d"] = json.dumps(new_data)

            if has_layout and layout is not None:
                ldata = layout if isinstance(layout, (dict, list)) else json.loads(layout)
                new_layout, lchanged = _rewrite_mu_fe(ldata)
                if lchanged:
                    sets.append("canvas_layout = :l")
                    params["l"] = json.dumps(new_layout)

            if sets:
                conn.execute(text(f"UPDATE scenarios SET {', '.join(sets)} WHERE id = :i"), params)


def _migrate_users_table():
    """SQLAlchemy's create_all doesn't add columns to an already-existing
    table, so new User columns (added after the table was first
    created) need a one-time ALTER TABLE. Idempotent — checks first."""
    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("users")}
    statements = []
    if "email" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN email VARCHAR(255)")
    if "is_active" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN is_active BOOLEAN DEFAULT TRUE")
    # Email verification + password reset. email_verified defaults TRUE here so
    # every account that existed before this feature is grandfathered in as
    # verified — only new signups (which set the value explicitly) start False.
    if "email_verified" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN email_verified BOOLEAN DEFAULT TRUE")
    if "verification_token_hash" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN verification_token_hash VARCHAR(64)")
    if "verification_expires" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN verification_expires TIMESTAMP")
    if "reset_token_hash" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN reset_token_hash VARCHAR(64)")
    if "reset_expires" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN reset_expires TIMESTAMP")
    if not statements:
        return
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _migrate_station_stats_table():
    """create_all doesn't add columns to an already-existing table —
    one-time ALTER TABLE for columns added after station_stats already
    existed in deployed DBs. Idempotent."""
    inspector = inspect(engine)
    if "station_stats" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("station_stats")}
    statements = []
    if "failure_counts_per_machine" not in existing:
        statements.append("ALTER TABLE station_stats ADD COLUMN failure_counts_per_machine JSON")
    if "rack_lane_count" not in existing:
        statements.append("ALTER TABLE station_stats ADD COLUMN rack_lane_count INTEGER")
    if "rack_occupied" not in existing:
        statements.append("ALTER TABLE station_stats ADD COLUMN rack_occupied INTEGER")
    for col in ("conveyor_length", "conveyor_speed", "transport_time"):
        if col not in existing:
            statements.append(f"ALTER TABLE station_stats ADD COLUMN {col} FLOAT")
    if "sensor_passed" not in existing:
        statements.append("ALTER TABLE station_stats ADD COLUMN sensor_passed INTEGER")
    if not statements:
        return
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _migrate_scenarios_table():
    """One-time ALTER TABLE for scenario columns added after the table
    already existed in deployed DBs. Idempotent."""
    inspector = inspect(engine)
    if "scenarios" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("scenarios")}
    if "canvas_layout" not in existing:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE scenarios ADD COLUMN canvas_layout JSON"))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency — yields a DB session, closes on exit."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
