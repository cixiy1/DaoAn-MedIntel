"""数据层：SQLite（标准库 sqlite3，无额外依赖）。

三张表：users / diagnoses / audit_logs。写入即落盘，进程重启不丢。
每次操作独立开连接：FastAPI 的同步接口跑在线程池里，共享连接反而要加锁。
"""
from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    role          TEXT NOT NULL DEFAULT 'farmer',   -- farmer / technician / admin
    password_hash TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS diagnoses (
    id          TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    file_name   TEXT,
    category    TEXT NOT NULL,
    confidence  REAL NOT NULL,
    is_unknown  INTEGER NOT NULL DEFAULT 0,
    explanation TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_diag_user_time ON diagnoses(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS audit_logs (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    time    TEXT NOT NULL,
    type    TEXT NOT NULL,
    actor   TEXT NOT NULL,
    result  TEXT NOT NULL,
    detail  TEXT,
    ip      TEXT NOT NULL DEFAULT '',
    ua      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(time DESC);
"""

# 老库升级：加列而不是重建，已有诊断记录不能丢
MIGRATIONS = [
    ("users", "password_hash", "ALTER TABLE users ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''"),
    ("audit_logs", "ip", "ALTER TABLE audit_logs ADD COLUMN ip TEXT NOT NULL DEFAULT ''"),
    ("audit_logs", "ua", "ALTER TABLE audit_logs ADD COLUMN ua TEXT NOT NULL DEFAULT ''"),
]

SEED_USERS = [("农户A", "farmer"), ("农技员B", "technician"), ("农户C", "farmer"), ("管理员", "admin")]
# 演示口令。上线前必须改：AUTH_REQUIRED=1 时启动日志会提示。
SEED_PASSWORD = "daoan123"
SEED_DIAGNOSES = [
    ("D20261001", "农户A", "demo-leaf.jpg", "稻瘟病", 0.91, 0, "已提示复核", "2026-10-01 09:12"),
    ("D20260928", "农户A", "leaf-0928.jpg", "正常叶片", 0.97, 0, "—", "2026-09-28 16:40"),
    ("D20260925", "农技员B", "blur-0925.jpg", "未知/需复核", 0.42, 1, "低置信已拒识", "2026-09-25 11:05"),
    ("D20260920", "农户C", "blight-0920.jpg", "白叶枯病", 0.88, 0, "已提示复核", "2026-09-20 08:30"),
]
SEED_AUDITS = [
    ("2026-10-01 09:12", "诊断", "农户A", "通过", "稻瘟病 0.91"),
    ("2026-09-25 11:05", "拒识", "农技员B", "拦截", "低置信 0.42 → 人工复核"),
    ("2026-09-22 14:33", "注入防护", "system", "拦截", "检测到指令注入特征"),
    ("2026-09-20 08:30", "诊断", "农户C", "通过", "白叶枯病 0.88"),
]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class Store:
    def __init__(self, db_path: str, seed: bool = True) -> None:
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)
        if seed:
            self.seed()

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """补列。SQLite 没有 ADD COLUMN IF NOT EXISTS，只能先查表结构。"""
        for table, column, ddl in MIGRATIONS:
            cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                conn.execute(ddl)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            # WAL：读写互不阻塞，树莓派上并发诊断时不会互相卡 "database is locked"
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    # -- 初始化 ------------------------------------------------------------
    def seed(self) -> None:
        from .auth import hash_password

        with self._conn() as conn:
            if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
                # 老库：用户已存在但没有口令，补齐演示口令，否则开鉴权后没人能登录
                conn.execute(
                    "UPDATE users SET password_hash = ? WHERE password_hash = ''",
                    (hash_password(SEED_PASSWORD),),
                )
                return
            conn.executemany(
                "INSERT INTO users(name, role, password_hash) VALUES (?,?,?)",
                [(n, r, hash_password(SEED_PASSWORD)) for n, r in SEED_USERS],
            )
            ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM users")}
            conn.executemany(
                "INSERT INTO diagnoses(id, user_id, file_name, category, confidence, is_unknown, explanation, created_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                [(d[0], ids[d[1]], d[2], d[3], d[4], d[5], d[6], d[7]) for d in SEED_DIAGNOSES],
            )
            conn.executemany(
                "INSERT INTO audit_logs(time, type, actor, result, detail) VALUES (?,?,?,?,?)", SEED_AUDITS
            )

    # -- 用户 --------------------------------------------------------------
    def user_by_name(self, name: str) -> sqlite3.Row | None:
        with self._conn() as conn:
            return conn.execute("SELECT * FROM users WHERE name = ?", (name,)).fetchone()

    def authenticate(self, name: str, password: str) -> sqlite3.Row | None:
        """口令校验。用户不存在与口令错误返回同一个 None，避免暴露账号是否存在。"""
        from .auth import verify_password

        row = self.user_by_name(name)
        if row is None or not row["password_hash"]:
            return None
        return row if verify_password(password, row["password_hash"]) else None

    def set_password(self, name: str, password: str) -> bool:
        from .auth import hash_password

        with self._conn() as conn:
            cur = conn.execute("UPDATE users SET password_hash = ? WHERE name = ?", (hash_password(password), name))
            return cur.rowcount > 0

    # -- 诊断记录 ----------------------------------------------------------
    def add_diagnosis(
        self,
        user: str,
        file_name: str,
        category: str,
        confidence: float,
        is_unknown: bool,
        explanation: str = "",
    ) -> str:
        with self._conn() as conn:
            row = conn.execute("SELECT id FROM users WHERE name = ?", (user,)).fetchone()
            if row is None:
                conn.execute("INSERT INTO users(name) VALUES (?)", (user,))
                user_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            else:
                user_id = row["id"]
            diag_id = "D" + datetime.now().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:4]
            conn.execute(
                "INSERT INTO diagnoses(id, user_id, file_name, category, confidence, is_unknown, explanation, created_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (diag_id, user_id, file_name, category, confidence, int(is_unknown), explanation, _now()),
            )
            return diag_id

    def list_diagnoses(self, user: str | None = None, limit: int = 20) -> list[dict]:
        """user 为 None 表示不按用户过滤（如农技员/管理员视角）。

        explanation 一并带出：历史页要能点开看当初那份报告，只有类别和置信度
        等于让人重新猜一遍当时的结论。fileName 用来区分记录来源——
        capture- 开头是定格分析留下的，live- 开头是只存结论的那一种。
        """
        sql = (
            "SELECT d.id, d.category, d.confidence, d.is_unknown, d.file_name,"
            " d.explanation, u.name AS user, d.created_at"
            " FROM diagnoses d JOIN users u ON u.id = d.user_id"
        )
        params: list = []
        if user:
            sql += " WHERE u.name = ?"
            params.append(user)
        sql += " ORDER BY d.created_at DESC LIMIT ?"
        params.append(limit)
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "category": r["category"],
                "confidence": r["confidence"],
                "isUnknown": bool(r["is_unknown"]),
                "fileName": r["file_name"],
                "explanation": r["explanation"] or "",
                "user": r["user"],
                "createdAt": r["created_at"],
                # 低置信是「拒识后转人工」，正常记录是「按阈值正常出具」。
                # 这两个说法不能互换：以前把正常记录也写成「已提示复核」，
                # 历史页上每条都像出了问题。
                "risk": "低置信 · 建议复核" if r["is_unknown"] else "高于阈值 · 正常出具",
            }
            for r in rows
        ]

    # -- 审计日志 ----------------------------------------------------------
    def add_audit(
        self,
        type_: str,
        actor: str,
        result: str,
        detail: str = "",
        *,
        ip: str = "",
        ua: str = "",
        conn: sqlite3.Connection | None = None,
    ) -> None:
        params = (_now(), type_, actor, result, detail, ip, ua)
        sql = "INSERT INTO audit_logs(time, type, actor, result, detail, ip, ua) VALUES (?,?,?,?,?,?,?)"
        if conn is not None:
            conn.execute(sql, params)
            return
        with self._conn() as c:
            c.execute(sql, params)

    def list_audits(self, limit: int = 20) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT time, type, actor, result, detail, ip, ua FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def count_audits_by_result(self) -> dict[str, int]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT result, COUNT(*) AS n FROM audit_logs GROUP BY result"
            ).fetchall()
        return {r["result"]: r["n"] for r in rows}

    def count_by_category(self) -> dict[str, int]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT category, COUNT(*) AS n FROM diagnoses GROUP BY category ORDER BY n DESC"
            ).fetchall()
        return {r["category"]: r["n"] for r in rows}
