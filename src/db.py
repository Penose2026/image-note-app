"""SQLite 数据访问层。

表结构：
  images  : 图片元数据（标题、学科、路径、上传时间、整图 OCR 文本）
  regions : 标注框（相对于图片的归一化坐标 0~1，y 轴自下向上）
  notes   : 笔记（与 region 一对一，支持收起状态）
  note_images : 标注笔记附加图片（只保存文件名，文件在应用私有目录）

删除 image 会通过外键级联删除其 regions 与 notes；
删除 region 会级联删除其 note；删除 note 会级联删除 note_images。
"""
import os
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

try:
    import sqlite3
except ImportError:  # pragma: no cover - CPython 默认自带
    sqlite3 = None

from . import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS images (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL DEFAULT '',
    subject     TEXT    NOT NULL DEFAULT '未分类',
    file_path   TEXT    NOT NULL,
    created_at  TEXT    NOT NULL,
    ocr_text    TEXT    NOT NULL DEFAULT '',
    ocr_meta    TEXT    NOT NULL DEFAULT '',
    sub_field   TEXT    DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sub_fields (
    subject     TEXT NOT NULL,
    name        TEXT NOT NULL,
    UNIQUE (subject, name)
);
CREATE TABLE IF NOT EXISTS regions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id    INTEGER NOT NULL,
    x           REAL    NOT NULL,
    y           REAL    NOT NULL,
    w           REAL    NOT NULL,
    h           REAL    NOT NULL,
    label       TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    region_id   INTEGER NOT NULL,
    content     TEXT    NOT NULL DEFAULT '',
    collapsed   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL,
    FOREIGN KEY (region_id) REFERENCES regions(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_images_subject ON images(subject);
CREATE INDEX IF NOT EXISTS idx_regions_image  ON regions(image_id);
CREATE INDEX IF NOT EXISTS idx_notes_region   ON notes(region_id);
CREATE TABLE IF NOT EXISTS note_images (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id     INTEGER NOT NULL,
    file_name   TEXT    NOT NULL,
    created_at  TEXT    NOT NULL,
    FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_note_images_note ON note_images(note_id);
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL DEFAULT ''
);
"""


class Database:
    """线程安全的轻量 SQLite 封装（应用规模小，使用单连接 + 锁即可）。"""

    def __init__(self, path: Optional[str] = None):
        if sqlite3 is None:
            raise RuntimeError("当前运行环境缺少 sqlite3 模块，无法初始化数据库。")
        self.path = path or config.get_db_path()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._migrate_schema()
            self._conn.commit()

    # ---------------------------------------------------------------- 通用
    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _query(self, sql: str, params: tuple = ()) -> List[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def _migrate_schema(self) -> None:
        columns = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(images)").fetchall()
        }
        if "sub_field" not in columns:
            try:
                self._conn.execute(
                    "ALTER TABLE images ADD COLUMN sub_field TEXT DEFAULT ''"
                )
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS sub_fields ("
            "subject TEXT NOT NULL, "
            "name TEXT NOT NULL, "
            "UNIQUE (subject, name)"
            ")"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS settings ("
            "key TEXT PRIMARY KEY, "
            "value TEXT NOT NULL DEFAULT ''"
            ")"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS note_images ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "note_id INTEGER NOT NULL, "
            "file_name TEXT NOT NULL, "
            "created_at TEXT NOT NULL, "
            "FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE"
            ")"
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_note_images_note ON note_images(note_id)"
        )

    # ------------------------------------------------------------ 键值设置
    def get_setting(self, key: str, default: str = "") -> str:
        """读取一项设置（不存在返回 default）。"""
        try:
            row = self._query(
                "SELECT value FROM settings WHERE key = ?", (key,)
            )
        except Exception:  # noqa: BLE001
            return default
        return row[0]["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        """写入一项设置（存在则更新）。"""
        self._exec(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, "" if value is None else str(value)),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def reopen(self) -> None:
        """关闭并重新打开连接。

        用于「恢复备份」：先 close() 释放文件句柄，让 import_backup() 覆盖数据库文件，
        再 reopen() 重新读到恢复后的数据。
        """
        with self._lock:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
            self._conn = sqlite3.connect(self.path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.executescript(_SCHEMA)
            self._migrate_schema()
            self._conn.commit()

    # -------------------------------------------------------------- images
    def add_image(
        self, title: str, subject: str, file_path: str, sub_field: str = ""
    ) -> int:
        cur = self._exec(
            "INSERT INTO images (title, subject, file_path, created_at, sub_field) "
            "VALUES (?,?,?,?,?)",
            (title, subject, file_path, _now(), sub_field),
        )
        return int(cur.lastrowid)

    def add_sub_field(self, subject: str, name: str) -> None:
        self._exec(
            "INSERT OR IGNORE INTO sub_fields (subject, name) VALUES (?, ?)",
            (subject, name),
        )

    def list_sub_fields(self, subject: Optional[str] = None) -> List[str]:
        if subject is None:
            rows = self._query("SELECT DISTINCT name FROM sub_fields ORDER BY name")
        else:
            rows = self._query(
                "SELECT name FROM sub_fields WHERE subject = ? ORDER BY name",
                (subject,),
            )
        return [row["name"] for row in rows]

    def delete_sub_field(self, subject: str, name: str) -> bool:
        """删除某学科下的分支领域（只清空图片标记，不删除任何图片/标注/笔记）。

        在一个事务中：先把该学科下 images.sub_field 等于 name 的记录清空为 ''，
        再删除 sub_fields 中对应的分支登记；任何一步出错都回滚并继续抛出。
        返回是否影响了至少一行（图片被清空或分支登记被删除）。
        """
        if not subject or not subject.strip() or not name or not name.strip():
            return False

        with self._lock:
            try:
                updated = self._conn.execute(
                    "UPDATE images SET sub_field = '' "
                    "WHERE subject = ? AND COALESCE(sub_field, '') = ?",
                    (subject, name),
                )
                deleted = self._conn.execute(
                    "DELETE FROM sub_fields WHERE subject = ? AND name = ?",
                    (subject, name),
                )
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
        return bool((updated.rowcount or 0) or (deleted.rowcount or 0))

    def list_images(
        self, subject: Optional[str] = None, keyword: str = "", sub_field: str = ""
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM images"
        where, params = [], []
        if subject and subject != "全部":
            where.append("subject = ?")
            params.append(subject)
        if keyword:
            where.append("(title LIKE ? OR ocr_text LIKE ? OR COALESCE(sub_field, '') LIKE ?)")
            params.extend([f"%{keyword}%"] * 3)
        if sub_field and sub_field != "全部":
            where.append("COALESCE(sub_field, '') = ?")
            params.append(sub_field)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY datetime(created_at) DESC, id DESC"
        return [dict(r) for r in self._query(sql, tuple(params))]

    def get_image(self, image_id: int) -> Optional[Dict[str, Any]]:
        rows = self._query("SELECT * FROM images WHERE id = ?", (image_id,))
        return dict(rows[0]) if rows else None

    def update_image(self, image_id: int, **fields: Any) -> None:
        allowed = {"title", "subject", "ocr_text", "ocr_meta", "file_path", "sub_field"}
        keys = [k for k in fields if k in allowed]
        if not keys:
            return
        sets = ", ".join(f"{k} = ?" for k in keys)
        self._exec(
            f"UPDATE images SET {sets} WHERE id = ?",
            tuple(fields[k] for k in keys) + (image_id,),
        )

    def delete_image(self, image_id: int) -> None:
        """删除图片记录（连同标注框与笔记，由外键级联完成）。"""
        self._exec("DELETE FROM images WHERE id = ?", (image_id,))

    def remap_image_paths(self, new_images_dir: str) -> int:
        """把所有 images.file_path 重写为 new_images_dir 下的同名路径。

        用于「恢复备份」：备份在来源端导出时记录的是来源端的绝对路径，
        恢复到本机（尤其是跨 APK / Termux 平台）后需要重映射到本机图片目录。
        仅更新数据库记录，不移动文件；返回重写的行数。
        """
        changed = 0
        for row in self._query("SELECT id, file_path FROM images"):
            name = os.path.basename(row["file_path"] or "")
            if not name:
                continue
            new_path = os.path.join(new_images_dir, name)
            if new_path != row["file_path"]:
                self._exec(
                    "UPDATE images SET file_path = ? WHERE id = ?",
                    (new_path, row["id"]),
                )
                changed += 1
        return changed

    # ------------------------------------------------------------- regions
    def add_region(self, image_id: int, x: float, y: float, w: float, h: float, label: str = "") -> int:
        cur = self._exec(
            "INSERT INTO regions (image_id, x, y, w, h, label, created_at) VALUES (?,?,?,?,?,?,?)",
            (image_id, x, y, w, h, label, _now()),
        )
        return int(cur.lastrowid)

    def list_regions(self, image_id: int) -> List[Dict[str, Any]]:
        return [
            dict(r)
            for r in self._query(
                "SELECT * FROM regions WHERE image_id = ? ORDER BY id ASC", (image_id,)
            )
        ]

    def update_region(self, region_id: int, **fields: Any) -> None:
        allowed = {"x", "y", "w", "h", "label"}
        keys = [k for k in fields if k in allowed]
        if not keys:
            return
        sets = ", ".join(f"{k} = ?" for k in keys)
        self._exec(
            f"UPDATE regions SET {sets} WHERE id = ?",
            tuple(fields[k] for k in keys) + (region_id,),
        )

    def delete_region(self, region_id: int) -> None:
        self._exec("DELETE FROM regions WHERE id = ?", (region_id,))

    # --------------------------------------------------------------- notes
    def add_note(self, region_id: int, content: str = "") -> int:
        cur = self._exec(
            "INSERT INTO notes (region_id, content, created_at, updated_at) VALUES (?,?,?,?)",
            (region_id, content, _now(), _now()),
        )
        return int(cur.lastrowid)

    def get_note_for_region(self, region_id: int) -> Optional[Dict[str, Any]]:
        rows = self._query(
            "SELECT * FROM notes WHERE region_id = ? ORDER BY id ASC LIMIT 1", (region_id,)
        )
        return dict(rows[0]) if rows else None

    def update_note(self, note_id: int, content: Optional[str] = None, collapsed: Optional[bool] = None) -> None:
        sets, params = [], []
        if content is not None:
            sets.append("content = ?")
            params.append(content)
        if collapsed is not None:
            sets.append("collapsed = ?")
            params.append(1 if collapsed else 0)
        if not sets:
            return
        sets.append("updated_at = ?")
        params.append(_now())
        params.append(note_id)
        self._exec(f"UPDATE notes SET {', '.join(sets)} WHERE id = ?", tuple(params))

    def delete_note(self, note_id: int) -> None:
        self._exec("DELETE FROM notes WHERE id = ?", (note_id,))

    # --------------------------------------------------------- note_images
    def add_note_image(self, note_id: int, file_name: str) -> int:
        """为笔记添加一张附加图片记录（只保存文件名，不保存绝对路径）。"""
        if (
            not file_name
            or os.path.basename(file_name) != file_name
            or "/" in file_name
            or "\\" in file_name
        ):
            raise ValueError("file_name 必须是纯文件名")
        cur = self._exec(
            "INSERT INTO note_images (note_id, file_name, created_at) VALUES (?,?,?)",
            (note_id, file_name, _now()),
        )
        return int(cur.lastrowid)

    def list_note_images(self, note_id: int) -> List[Dict[str, Any]]:
        return [
            dict(r)
            for r in self._query(
                "SELECT * FROM note_images WHERE note_id = ? ORDER BY id ASC",
                (note_id,),
            )
        ]

    def delete_note_image(self, image_id: int) -> None:
        """删除一条附加图片记录（仅删记录，不处理文件）。"""
        self._exec("DELETE FROM note_images WHERE id = ?", (image_id,))

    def list_note_images_for_region(self, region_id: int) -> List[str]:
        """收集某标注区域内所有笔记的附加图片文件名（用于删除前清理）。"""
        rows = self._query(
            "SELECT ni.file_name FROM note_images ni "
            "JOIN notes n ON n.id = ni.note_id "
            "WHERE n.region_id = ? ORDER BY ni.id ASC",
            (region_id,),
        )
        return [r["file_name"] for r in rows]

    def list_note_images_for_image(self, image_id: int) -> List[str]:
        """收集某图片下所有标注区域笔记的附加图片文件名（用于删除前清理）。"""
        rows = self._query(
            "SELECT ni.file_name FROM note_images ni "
            "JOIN notes n ON n.id = ni.note_id "
            "JOIN regions r ON r.id = n.region_id "
            "WHERE r.image_id = ? ORDER BY ni.id ASC",
            (image_id,),
        )
        return [r["file_name"] for r in rows]

    # ------------------------------------------------------------ 统计
    def subject_counts(self) -> Dict[str, int]:
        rows = self._query("SELECT subject, COUNT(*) AS n FROM images GROUP BY subject")
        return {r["subject"]: r["n"] for r in rows}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
