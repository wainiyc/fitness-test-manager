# -*- coding: utf-8 -*-
"""
db.py —— 数据访问层（V2.1.0）
------------------------------------------------------------------
* SQLite 单文件数据库：<程序目录>/data/data.db（备份 data/backup/）
* 开启 WAL，所有写操作走事务
* students：学生，年级字段写成「2023级」（= 初一入学年份，建档后不变）
* scores：体测成绩，按（测试号, 考试日期 YYYY-MM）唯一
* daily_scores：日常参与情况考核成绩，按（身份证号, 考试日期 YYYY-MM）唯一
* 时期/学期/等级都是查询时按「年级 + 考试日期」现算，不落库
"""
import glob
import hashlib
import os
import shutil
import sqlite3
import datetime
from contextlib import contextmanager

import config
from utils import helpers, secure


# ==================== 连接 ====================
# 整库加密：优先使用 SQLCipher（未安装时退回标准 sqlite3，仅能打开明文库）
try:
    from sqlcipher3 import dbapi2 as _sqlcipher
except Exception:                                   # pragma: no cover
    _sqlcipher = None
_BACKEND = _sqlcipher or sqlite3
_ROW = (_sqlcipher.Row if _sqlcipher else sqlite3.Row)
_DB_KEY_HEX = ""


def set_db_key(dek_hex: str) -> None:
    """设置当前数据库的解密密钥（32 字节 DEK 的十六进制）。"""
    global _DB_KEY_HEX
    _DB_KEY_HEX = (dek_hex or "").strip()


def get_db_key() -> str:
    return _DB_KEY_HEX


def has_key() -> bool:
    return bool(_DB_KEY_HEX)


def is_encrypted_file(path: str = "") -> bool:
    """文件是否已是 SQLCipher 加密库（看文件头是否为明文 SQLite）。"""
    path = path or config.DB_PATH
    try:
        with open(path, "rb") as fp:
            head = fp.read(16)
        return not head.startswith(b"SQLite format 3")
    except OSError:
        return False


@contextmanager
def get_conn():
    conn = _BACKEND.connect(config.DB_PATH, timeout=20)
    conn.row_factory = _ROW
    try:
        if _DB_KEY_HEX:
            conn.execute("PRAGMA key = \"x'%s'\"" % _DB_KEY_HEX)
            conn.execute("SELECT count(*) FROM sqlite_master").fetchone()   # 校验密钥
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _score_cols_sql(indent="            "):
    return (",\n" + indent).join(
        "{} TEXT DEFAULT ''".format(c) for c in config.SCORE_COLUMNS)


# ==================== 建库 ====================
def init_db() -> None:
    config.ensure_dirs()
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                test_no    TEXT NOT NULL UNIQUE,
                name       TEXT NOT NULL,
                id_card    TEXT DEFAULT '',
                gender     TEXT DEFAULT '',
                class_name TEXT DEFAULT '',
                grade      TEXT DEFAULT '',
                school     TEXT DEFAULT '',
                created_at TEXT DEFAULT '',
                updated_at TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS daily_scores (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                id_card     TEXT NOT NULL,
                test_no     TEXT DEFAULT '',
                name        TEXT DEFAULT '',
                school      TEXT DEFAULT '',
                class_name  TEXT DEFAULT '',
                gender      TEXT DEFAULT '',
                exam_date   TEXT NOT NULL,
                grade       TEXT DEFAULT '',
                stage       TEXT DEFAULT '',
                semester    TEXT DEFAULT '',
                item        TEXT DEFAULT '',
                score       TEXT DEFAULT '',
                remark      TEXT DEFAULT '',
                created_at  TEXT DEFAULT '',
                updated_at  TEXT DEFAULT '',
                UNIQUE (id_card, exam_date)
            );
            """
        )

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS skill_scores (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                id_card     TEXT NOT NULL,
                test_no     TEXT DEFAULT '',
                name        TEXT DEFAULT '',
                school      TEXT DEFAULT '',
                class_name  TEXT DEFAULT '',
                gender      TEXT DEFAULT '',
                grade       TEXT DEFAULT '',
                exam_date   TEXT DEFAULT '',   -- 考试时间 YYYY-MM（初三下学期）
                score       TEXT DEFAULT '',
                exempt      TEXT DEFAULT '',
                created_at  TEXT DEFAULT '',
                updated_at  TEXT DEFAULT '',
                UNIQUE (id_card)
            );
            """
        )

        score_cols = {r["name"] for r in conn.execute("PRAGMA table_info(scores)")}
        if not score_cols:
            conn.executescript(
                """
                CREATE TABLE scores (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    test_no     TEXT NOT NULL,
                    exam_date   TEXT NOT NULL,
                    stage       TEXT DEFAULT '',   -- 导入时固化的时期：初一/初二/初三
                    %s,
                    created_at  TEXT DEFAULT '',
                    updated_at  TEXT DEFAULT '',
                    UNIQUE (test_no, exam_date)
                );
                """ % _score_cols_sql()
            )

        # 手动补录标记：1 = 手动记录（不占考试批次）
        for table in ("scores", "daily_scores", "skill_scores"):
            tcols = {r["name"] for r in conn.execute("PRAGMA table_info(%s)" % table)}
            if tcols and "manual" not in tcols:
                conn.execute("ALTER TABLE %s ADD COLUMN manual INTEGER DEFAULT 0" % table)

        # 旧库补列（新建库已包含）
        stu_cols = {r["name"] for r in conn.execute("PRAGMA table_info(students)")}
        if "force_flag" not in stu_cols:
            conn.execute("ALTER TABLE students ADD COLUMN force_flag INTEGER DEFAULT 0")
        if "force_reason" not in stu_cols:
            conn.execute("ALTER TABLE students ADD COLUMN force_reason TEXT DEFAULT ''")

        # 旧库补 stage 列，并按「年级 + 考试日期」固化一次（之后不再随年级变化）
        score_cols_all = {r["name"] for r in conn.execute("PRAGMA table_info(scores)")}
        if "stage" not in score_cols_all:
            conn.execute("ALTER TABLE scores ADD COLUMN stage TEXT DEFAULT ''")
        if "remark" not in score_cols_all:
            conn.execute("ALTER TABLE scores ADD COLUMN remark TEXT DEFAULT ''")
        try:
            pending = conn.execute(
                "SELECT s.id, s.exam_date, st.grade FROM scores s"
                " LEFT JOIN students st ON st.test_no = s.test_no"
                " WHERE IFNULL(s.stage,'')=''").fetchall()
            for r in pending:
                stage = helpers.stage_of(r["grade"], r["exam_date"])
                if stage:
                    conn.execute("UPDATE scores SET stage=? WHERE id=?", (stage, r["id"]))
        except sqlite3.Error:
            pass

        # 身份证号唯一（只约束非空值；已有重复时会建不起来，界面会提示）
        try:
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uniq_students_id_card "
                         "ON students(id_card) WHERE id_card <> ''")
        except sqlite3.IntegrityError:
            pass

        conn.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_students_id_card ON students(id_card);
            CREATE INDEX IF NOT EXISTS idx_students_name ON students(name);
            CREATE INDEX IF NOT EXISTS idx_students_school ON students(school);
            CREATE INDEX IF NOT EXISTS idx_students_grade ON students(grade);
            CREATE INDEX IF NOT EXISTS idx_scores_test_no ON scores(test_no);
            CREATE INDEX IF NOT EXISTS idx_scores_exam_date ON scores(exam_date);
            CREATE INDEX IF NOT EXISTS idx_daily_card ON daily_scores(id_card);
            CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_scores(exam_date);
            CREATE INDEX IF NOT EXISTS idx_skill_card ON skill_scores(id_card);
            CREATE INDEX IF NOT EXISTS idx_skill_date ON skill_scores(exam_date);
            """
        )

        row = conn.execute("SELECT value FROM settings WHERE key='password_hash'").fetchone()
        if not row:
            conn.execute("INSERT INTO settings(key, value) VALUES(?, ?)",
                         ("password_hash", hash_password(config.DEFAULT_PASSWORD)))
        conn.execute("INSERT INTO settings(key, value) VALUES('db_version', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (config.APP_VERSION,))


# ==================== 明文库 → 加密库迁移 ====================
TABLES = ("students", "scores", "daily_scores", "skill_scores", "settings")


def _table_columns(conn, table):
    try:
        return [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]
    except Exception:
        return []


def _table_count(conn, table):
    try:
        return conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
    except Exception:
        return 0


def migrate_to_encrypted(dek_hex: str) -> dict:
    """
    把明文 data.db 整体迁移成 SQLCipher 加密库。
      1. 先把明文库完整备份到 data/backup/
      2. 新建加密临时库：复制表结构与索引，再逐表搬数据（只搬两边都有的列）
      3. 逐表核对行数，全部一致才替换；否则删除临时库并报错（原库不动）
    返回 {'backup': 备份路径, 'tables': {表: 行数}}
    """
    config.ensure_dirs()
    src_path = config.DB_PATH
    if not os.path.isfile(src_path):
        raise FileNotFoundError("找不到需要迁移的数据库：%s" % src_path)
    if is_encrypted_file(src_path):
        return {"backup": "", "tables": {}}

    # ---- 1. 备份 ----
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = os.path.join(config.BACKUP_DIR, "data_plaintext_%s.db" % stamp)
    src = sqlite3.connect(src_path, timeout=20)
    try:
        src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass
    src.close()
    shutil.copy2(src_path, backup)

    # ---- 2. 建加密库并搬数据 ----
    tmp_path = src_path + ".enc_new"
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(tmp_path + suffix)
        except OSError:
            pass

    src = sqlite3.connect(src_path, timeout=20)
    dst = _sqlcipher.connect(tmp_path, timeout=20)
    report = {}
    try:
        dst.execute("PRAGMA key = \"x'%s'\"" % dek_hex)
        # 表结构 + 索引
        schema = src.execute(
            "SELECT type, name, sql FROM sqlite_master"
            " WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'").fetchall()
        for kind in ("table", "index", "trigger", "view"):
            for typ, name, sql in schema:
                if typ == kind:
                    dst.execute(sql)
        # 数据
        for table in TABLES:
            src_cols = _table_columns(src, table)
            dst_cols = _table_columns(dst, table)
            if not dst_cols:
                continue
            cols = [c for c in src_cols if c in dst_cols]
            if not cols:
                continue
            col_sql = ", ".join('"%s"' % c for c in cols)
            marks = ", ".join(["?"] * len(cols))
            rows = src.execute('SELECT %s FROM "%s"' % (col_sql, table)).fetchall()
            dst.executemany('INSERT INTO "%s"(%s) VALUES(%s)' % (table, col_sql, marks),
                            rows)
            report[table] = len(rows)
        dst.commit()

        # ---- 3. 校验行数 ----
        for table in TABLES:
            if table not in report:
                continue
            expect = _table_count(src, table)
            got = _table_count(dst, table)
            if expect != got:
                raise RuntimeError("迁移校验失败：%s 期望 %d 行，实际 %d 行"
                                   % (table, expect, got))
    except Exception:
        try:
            dst.close()
        finally:
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(tmp_path + suffix)
                except OSError:
                    pass
            src.close()
        raise
    dst.close()
    src.close()

    # ---- 4. 替换 ----
    for suffix in ("-wal", "-shm"):
        try:
            os.remove(src_path + suffix)
        except OSError:
            pass
    os.replace(tmp_path, src_path)

    # ---- 5. 清理明文残留（默认不留） ----
    removed = 0
    if not getattr(config, "KEEP_PLAINTEXT_BACKUP", False):
        for f in glob.glob(os.path.join(config.BACKUP_DIR, "*.db")):
            if f == backup or not is_encrypted_file(f):
                try:
                    os.remove(f)
                    removed += 1
                except OSError:
                    pass
    return {"backup": "" if removed else backup, "tables": report,
            "plaintext_removed": removed}


def verify_plaintext_password(raw: str, path: str = "") -> bool:
    """明文库时代的历史密码校验（迁移前登录用）。"""
    path = path or config.DB_PATH
    if not os.path.isfile(path):
        return False
    try:
        conn = sqlite3.connect(path, timeout=10)
        row = conn.execute("SELECT value FROM settings WHERE key='password_hash'"
                           ).fetchone()
        conn.close()
    except Exception:
        return False
    return bool(row) and row[0] == hash_password(raw)


# ==================== 二次密码（危险操作用，与登录密码不同） ====================
def has_op_password() -> bool:
    return bool(get_setting(secure.OP_KEY, ""))


def set_op_password(raw: str) -> None:
    set_setting(secure.OP_KEY, secure.hash_secret(raw))


def verify_op_password(raw: str) -> bool:
    return secure.check_secret(raw, get_setting(secure.OP_KEY, ""))


# ==================== 设置 / 密码 ====================
def hash_password(raw: str) -> str:
    return hashlib.sha256(("tice::" + (raw or "")).encode("utf-8")).hexdigest()


def get_setting(key: str, default: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def verify_password(raw: str) -> bool:
    return hash_password(raw) == get_setting("password_hash", "")


def change_password(new_raw: str) -> None:
    set_setting("password_hash", hash_password(new_raw))


# ==================== 备份 / 恢复 ====================
def backup_db(tag: str = "auto") -> str:
    config.ensure_dirs()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(config.BACKUP_DIR, "data_{}_{}.db".format(tag, stamp))
    src = _BACKEND.connect(config.DB_PATH, timeout=20)
    try:
        if _DB_KEY_HEX:
            src.execute("PRAGMA key = \"x'%s'\"" % _DB_KEY_HEX)
            src.execute("SELECT count(*) FROM sqlite_master").fetchone()
        dst = _BACKEND.connect(target, timeout=20)
        try:
            if _DB_KEY_HEX:
                dst.execute("PRAGMA key = \"x'%s'\"" % _DB_KEY_HEX)
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    _prune_backups()
    return target


def _prune_backups() -> None:
    files = sorted(f for f in glob.glob(os.path.join(config.BACKUP_DIR, "data_*.db"))
                   if "_plaintext_" not in os.path.basename(f))
    if len(files) > config.MAX_BACKUP_FILES:
        for f in files[: len(files) - config.MAX_BACKUP_FILES]:
            try:
                os.remove(f)
            except OSError:
                pass


def list_backups():
    items = []
    for path in glob.glob(os.path.join(config.BACKUP_DIR, "data_*.db")):
        try:
            st = os.stat(path)
            items.append((os.path.basename(path), round(st.st_size / 1024.0, 1),
                          datetime.datetime.fromtimestamp(st.st_mtime).strftime(
                              "%Y-%m-%d %H:%M:%S"), path))
        except OSError:
            continue
    items.sort(key=lambda x: x[2], reverse=True)
    return items


def restore_db(backup_path: str) -> None:
    if not os.path.exists(backup_path):
        raise FileNotFoundError("备份文件不存在：%s" % backup_path)
    check = _BACKEND.connect(backup_path)
    try:
        if _DB_KEY_HEX:
            check.execute("PRAGMA key = \"x'%s'\"" % _DB_KEY_HEX)
        names = {r[0] for r in check.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "students" not in names:
            raise ValueError("该文件不是本系统的备份文件（或与本机密钥不匹配），已取消恢复。")
    finally:
        check.close()
    try:
        backup_db("before_restore")
    except Exception:
        pass
    for suffix in ("-wal", "-shm"):
        p = config.DB_PATH + suffix
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass
    shutil.copy2(backup_path, config.DB_PATH)
    init_db()


# ==================== 学生 ====================
def _assert_card_unique(conn, card, exclude_id=None):
    """身份证号在系统内必须唯一（空值不参与）。"""
    card = helpers.normalize_id_card(card)
    if not card:
        return
    if exclude_id:
        row = conn.execute("SELECT test_no FROM students WHERE id_card=? AND id<>?",
                           (card, exclude_id)).fetchone()
    else:
        row = conn.execute("SELECT test_no FROM students WHERE id_card=?",
                           (card,)).fetchone()
    if row:
        raise ValueError("身份证号 %s 已被测试号 %s 使用；系统内身份证号必须唯一"
                         % (card, row["test_no"]))


def add_student(data: dict) -> int:
    ts = now_str()
    grade = helpers.normalize_grade(data.get("grade"))
    card = helpers.normalize_id_card(data.get("id_card") or "")
    force = 1 if data.get("force_flag") else 0
    with get_conn() as conn:
        _assert_card_unique(conn, card)
        cur = conn.execute(
            "INSERT INTO students(test_no, name, id_card, gender, class_name, grade, school,"
            " force_flag, force_reason, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ((data.get("test_no") or "").strip(), (data.get("name") or "").strip(),
             card, (data.get("gender") or "").strip(),
             (data.get("class_name") or "").strip(), grade,
             (data.get("school") or "").strip(), force,
             (data.get("force_reason") or "") if force else "", ts, ts))
        return cur.lastrowid


def update_student(student_id: int, data: dict) -> None:
    with get_conn() as conn:
        old = conn.execute("SELECT test_no FROM students WHERE id=?",
                           (student_id,)).fetchone()
        if not old:
            raise ValueError("学生不存在，可能已被删除。")
        old_no = old["test_no"]
        new_no = (data.get("test_no") or "").strip()
        card = helpers.normalize_id_card(data.get("id_card") or "")
        _assert_card_unique(conn, card, exclude_id=student_id)
        force = 1 if data.get("force_flag") else 0
        conn.execute(
            "UPDATE students SET test_no=?, name=?, id_card=?, gender=?, class_name=?,"
            " grade=?, school=?, force_flag=?, force_reason=?, updated_at=? WHERE id=?",
            (new_no, (data.get("name") or "").strip(), card,
             (data.get("gender") or "").strip(), (data.get("class_name") or "").strip(),
             helpers.normalize_grade(data.get("grade")),
             (data.get("school") or "").strip(), force,
             (data.get("force_reason") or "") if force else "", now_str(), student_id))
        if new_no and new_no != old_no:
            conn.execute("UPDATE scores SET test_no=? WHERE test_no=?", (new_no, old_no))


def delete_student(student_id: int, with_scores: bool = True) -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT test_no, id_card FROM students WHERE id=?",
                           (student_id,)).fetchone()
        if not row:
            return 0
        deleted = 0
        if with_scores:
            cur = conn.execute("DELETE FROM scores WHERE test_no=?", (row["test_no"],))
            deleted = cur.rowcount or 0
            if row["id_card"]:
                conn.execute("DELETE FROM daily_scores WHERE id_card=?", (row["id_card"],))
        conn.execute("DELETE FROM students WHERE id=?", (student_id,))
        return deleted


def _student_where(keyword="", school="", grade="", class_name=""):
    sql = " WHERE 1=1"
    args = []
    if keyword:
        like = "%" + keyword.strip() + "%"
        sql += " AND (test_no LIKE ? OR name LIKE ? OR id_card LIKE ? OR class_name LIKE ?)"
        args += [like, like, like, like]
    if school:
        sql += " AND school=?"
        args.append(school)
    if grade:
        sql += " AND grade=?"
        args.append(grade)
    if class_name:
        sql += " AND class_name=?"
        args.append(class_name)
    return sql, args


def list_students(keyword="", school="", grade="", class_name="", limit=3000, offset=0):
    where, args = _student_where(keyword, school, grade, class_name)
    sql = ("SELECT * FROM students" + where +
           " ORDER BY grade, school, class_name, test_no LIMIT ? OFFSET ?")
    with get_conn() as conn:
        return conn.execute(sql, args + [limit, offset]).fetchall()


def count_students(keyword="", school="", grade="", class_name="") -> int:
    where, args = _student_where(keyword, school, grade, class_name)
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM students" + where, args).fetchone()["c"]


def get_student_by_pk(student_id: int):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()


def find_students_by_card(id_card: str):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM students WHERE id_card=? ORDER BY test_no",
                            (id_card.strip(),)).fetchall()


def find_students_by_no(test_no: str):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM students WHERE test_no=?",
                            (test_no.strip(),)).fetchall()


def find_students_by_name(name: str):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM students WHERE name LIKE ? ORDER BY grade, class_name, test_no",
            ("%" + name.strip() + "%",)).fetchall()


def distinct_values(column: str):
    if column not in ("school", "grade", "class_name"):
        raise ValueError("非法列名")
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT {} v FROM students WHERE {}<>'' ORDER BY {}".format(
                column, column, column)).fetchall()
    return [r["v"] for r in rows]


def existing_test_nos() -> set:
    with get_conn() as conn:
        return {r["test_no"] for r in conn.execute("SELECT test_no FROM students")}


def student_index_by_no():
    with get_conn() as conn:
        return {r["test_no"]: dict(r) for r in conn.execute("SELECT * FROM students")}


def student_index_by_card():
    with get_conn() as conn:
        return {r["id_card"]: dict(r) for r in conn.execute(
            "SELECT * FROM students WHERE id_card<>''")}


# ==================== 体测成绩 ====================
def _decorate(rows):
    """补全 考试日期 / 年级 / 时期 / 学期 / 等级 等派生字段，返回 dict 列表。"""
    out = []
    for r in rows:
        d = dict(r)
        grade = helpers.normalize_grade(d.get("grade"))
        d["grade"] = grade
        d["grade_display"] = helpers.grade_display(grade)
        d["exam_label"] = helpers.record_label(d)
        stored_stage = helpers.clean_text(d.get("stage"))
        if stored_stage:
            # 时期在导入时已固化，留级/改年级都不会改变历史记录
            state, stage = "ok", stored_stage
        else:
            state, stage = helpers.stage_state(grade, d.get("exam_date"))
        d["stage_state"] = state
        d["stage"] = stage
        d["stage_period"] = helpers.period_label(stage)            # 体测：初一时期
        d["semester"] = helpers.semester_of(d.get("exam_date"))
        d["stage_sem"] = (stage + d["semester"]) if stage else ""  # 日常考核用
        d["level_band"] = helpers.grade_band(d.get("total_score"))
        out.append(d)
    return out


def get_scores_by_test_no(test_no: str):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM scores WHERE test_no=? ORDER BY exam_date",
                            (test_no,)).fetchall()
        stu = conn.execute("SELECT * FROM students WHERE test_no=?",
                           (test_no,)).fetchone()
    info = dict(stu) if stu else {}
    out = []
    for r in rows:
        d = dict(r)
        d.update({"name": info.get("name", ""), "grade": info.get("grade", ""),
                  "gender": info.get("gender", ""), "school": info.get("school", ""),
                  "class_name": info.get("class_name", ""),
                  "id_card": info.get("id_card", "")})
        out.append(d)
    return _decorate(out)


def get_score(score_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scores WHERE id=?", (score_id,)).fetchone()
    return _decorate([row])[0] if row else None


def list_exam_dates():
    with get_conn() as conn:
        rows = conn.execute("SELECT exam_date d FROM scores WHERE exam_date<>'' "
                            "GROUP BY exam_date ORDER BY exam_date").fetchall()
    return [r["d"] for r in rows]


def existing_pairs(exam_date: str) -> set:
    with get_conn() as conn:
        rows = conn.execute("SELECT test_no FROM scores WHERE exam_date=?",
                            (exam_date,)).fetchall()
    return {r["test_no"] for r in rows}


def occupied_stages():
    """
    每个学生已经占用的体测时期：{test_no: {初X: exam_date}}。
    用于“同一时期只能有一条体测成绩”的进口拦截（留级重读时会撞上）。
    """
    out = {}
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT s.test_no, s.exam_date, s.stage, st.grade FROM scores s"
            " LEFT JOIN students st ON st.test_no = s.test_no").fetchall()
    for r in rows:
        stage = helpers.clean_text(r["stage"]) or helpers.stage_of(r["grade"], r["exam_date"])
        if not stage:
            continue
        out.setdefault(r["test_no"], {})[stage] = r["exam_date"]
    return out


def upsert_scores(rows, overwrite: bool = True, exam_date: str = ""):
    """rows: [{'test_no','exam_date', ...}]；返回 (inserted, updated, skipped)"""
    inserted = updated = skipped = 0
    ts = now_str()
    cols = ["test_no", "exam_date", "stage", "manual"] + config.SCORE_COLUMNS
    with get_conn() as conn:
        for r in rows:
            test_no = (r.get("test_no") or "").strip()
            date = (r.get("exam_date") or exam_date or "").strip()
            # 时期在导入时固化；没给就按当前年级 + 考试日期算一次
            stage = (r.get("stage") or "").strip()
            if not stage:
                stu = conn.execute("SELECT grade FROM students WHERE test_no=?",
                                   (test_no,)).fetchone()
                stage = helpers.stage_of(stu["grade"] if stu else "", date)
            exists = conn.execute(
                "SELECT id FROM scores WHERE test_no=? AND exam_date=?",
                (test_no, date)).fetchone()
            manual = 1 if str(r.get("manual") or "0") in ("1", "true", "True") else 0
            values = [test_no, date, stage, manual] + [str(r.get(c, "") or "")
                                                      for c in config.SCORE_COLUMNS]
            if exists:
                if not overwrite:
                    skipped += 1
                    continue
                sets = ", ".join("{} = ?".format(c) for c in config.SCORE_COLUMNS)
                conn.execute("UPDATE scores SET " + sets + ", stage=?, manual=?,"
                             " updated_at=? WHERE id=?",
                             values[4:] + [stage, manual, ts, exists["id"]])
                updated += 1
            else:
                marks = ",".join(["?"] * len(cols))
                conn.execute("INSERT INTO scores(" + ",".join(cols) +
                             ", created_at, updated_at) VALUES(" + marks + ",?,?)",
                             values + [ts, ts])
                inserted += 1
    return inserted, updated, skipped


def update_score(score_id: int, values: dict) -> None:
    sets = ", ".join("{} = ?".format(c) for c in config.SCORE_COLUMNS)
    args = [str(values.get(c, "") or "") for c in config.SCORE_COLUMNS]
    with get_conn() as conn:
        conn.execute("UPDATE scores SET " + sets + ", updated_at=? WHERE id=?",
                     args + [now_str(), score_id])


def delete_score(score_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM scores WHERE id=?", (score_id,))


def list_forced_students(school=""):
    """强行注册（身份证异常但被放行）的学生名单。"""
    sql = "SELECT * FROM students WHERE force_flag=1"
    args = []
    if school:
        sql += " AND school=?"
        args.append(school)
    sql += " ORDER BY grade, school, class_name, test_no"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["grade_display"] = helpers.grade_display(d.get("grade"))
        out.append(d)
    return out


def count_forced() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM students WHERE force_flag=1"
                            ).fetchone()["c"]


def duplicate_cards():
    """库里重复的身份证号（用于自检；正常应始终为空）。"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id_card, COUNT(*) c, GROUP_CONCAT(test_no) nos FROM students"
            " WHERE id_card<>'' GROUP BY id_card HAVING c>1").fetchall()
    return [dict(r) for r in rows]


def count_scores_by_exam_date(exam_date: str) -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM scores WHERE exam_date=?",
                            (exam_date,)).fetchone()["c"]


def count_manual_by_exam_date(exam_date: str) -> int:
    """某场考试里手动补录的记录条数。"""
    with get_conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) c FROM scores WHERE exam_date=? AND IFNULL(manual,0)=1",
            (exam_date,)).fetchone()["c"]


def delete_scores_by_exam_date(exam_date: str) -> int:
    """删除某次考试（考试日期）的全部体测成绩，返回删除条数。"""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM scores WHERE exam_date=?", (exam_date,))
        return cur.rowcount or 0


def count_daily_by_exam_date(exam_date: str) -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM daily_scores WHERE exam_date=?",
                            (exam_date,)).fetchone()["c"]


def delete_daily_by_exam_date(exam_date: str) -> int:
    """删除某个成绩上传时间的全部日常考核成绩，返回删除条数。"""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM daily_scores WHERE exam_date=?", (exam_date,))
        return cur.rowcount or 0


def count_scores() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM scores").fetchone()["c"]


def fetch_scores_joined(school="", grade="", exam_date="", test_no="", keyword="",
                        stage=""):
    """成绩 + 学生信息，返回带派生字段的 dict 列表。"""
    sql = ("SELECT s.*, st.name, st.gender, st.class_name, st.grade, st.school, st.id_card"
           " FROM scores s LEFT JOIN students st ON st.test_no = s.test_no WHERE 1=1")
    args = []
    if school:
        sql += " AND st.school=?"
        args.append(school)
    if grade:
        sql += " AND st.grade=?"
        args.append(grade)
    if exam_date:
        sql += " AND s.exam_date=?"
        args.append(exam_date)
    if test_no:
        sql += " AND s.test_no=?"
        args.append(test_no)
    if keyword:
        like = "%" + keyword + "%"
        sql += " AND (st.name LIKE ? OR s.test_no LIKE ? OR st.id_card LIKE ?)"
        args += [like, like, like]
    sql += " ORDER BY s.exam_date DESC, st.grade, st.school, st.class_name, s.test_no"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    data = _decorate(rows)
    if stage:
        data = [d for d in data if d.get("stage") == stage]
    return data


def students_without_scores(school="", grade="", exam_date=""):
    """
    缺考名单：该次考试没有成绩记录的学生。
    注意：没有指定考试日期时「缺考」无从谈起，直接返回空，
    否则会把全校学生都当成缺考（V4.1.2 修复）。
    """
    if not exam_date:
        return []
    sql = "SELECT * FROM students st WHERE 1=1"
    args = []
    if school:
        sql += " AND st.school=?"
        args.append(school)
    if grade:
        sql += " AND st.grade=?"
        args.append(grade)
    if exam_date:
        sql += (" AND NOT EXISTS (SELECT 1 FROM scores s WHERE s.test_no=st.test_no"
                " AND s.exam_date=?)")
        args.append(exam_date)
    sql += " ORDER BY st.grade, st.school, st.class_name, st.test_no"
    with get_conn() as conn:
        return conn.execute(sql, args).fetchall()


# ==================== 日常参与情况考核 ====================
def daily_existing_cards(exam_date: str) -> set:
    with get_conn() as conn:
        rows = conn.execute("SELECT id_card FROM daily_scores WHERE exam_date=?",
                            (exam_date,)).fetchall()
    return {r["id_card"] for r in rows}


def list_daily_dates():
    with get_conn() as conn:
        rows = conn.execute("SELECT exam_date d FROM daily_scores WHERE exam_date<>'' "
                            "GROUP BY exam_date ORDER BY exam_date").fetchall()
    return [r["d"] for r in rows]


# daily_scores 中随导入更新的字段（与 SQL 一一对应，避免列数与参数不匹配）
DAILY_UPDATE_FIELDS = ["test_no", "name", "school", "class_name", "gender",
                       "grade", "stage", "semester", "item", "score", "remark"]


def upsert_daily(rows, overwrite: bool = True):
    """
    写入日常参与情况考核成绩，按（身份证号, 考试日期）唯一。
    返回 (inserted, updated, skipped)。SQL 的列名与参数都由同一份字段列表生成，
    不会出现“参数个数与占位符不一致”的问题。
    """
    inserted = updated = skipped = 0
    ts = now_str()
    insert_cols = ["id_card"] + DAILY_UPDATE_FIELDS + ["exam_date", "manual",
                                                      "created_at", "updated_at"]
    insert_sql = ("INSERT INTO daily_scores(" + ", ".join(insert_cols) + ") VALUES(" +
                  ",".join(["?"] * len(insert_cols)) + ")")
    update_sql = ("UPDATE daily_scores SET " +
                  ", ".join("%s=?" % c for c in DAILY_UPDATE_FIELDS) +
                  ", manual=?, updated_at=? WHERE id=?")
    with get_conn() as conn:
        for r in rows:
            card = (r.get("id_card") or "").strip()
            date = (r.get("exam_date") or "").strip()
            if not card or not date:
                skipped += 1
                continue
            payload = {}
            for f in DAILY_UPDATE_FIELDS:
                value = r.get(f, "")
                payload[f] = str(value) if value is not None else ""
            exists = conn.execute(
                "SELECT id FROM daily_scores WHERE id_card=? AND exam_date=?",
                (card, date)).fetchone()
            if exists:
                if not overwrite:
                    skipped += 1
                    continue
                manual = 1 if str(r.get("manual") or "0") in ("1", "true", "True") else 0
                conn.execute(update_sql,
                             [payload[f] for f in DAILY_UPDATE_FIELDS] +
                             [manual, ts, exists["id"]])
                updated += 1
            else:
                manual = 1 if str(r.get("manual") or "0") in ("1", "true", "True") else 0
                conn.execute(insert_sql,
                             [card] + [payload[f] for f in DAILY_UPDATE_FIELDS] +
                             [date, manual, ts, ts])
                inserted += 1
    return inserted, updated, skipped


def fetch_daily(school="", exam_date="", stage="", keyword="", grade=""):
    sql = "SELECT * FROM daily_scores WHERE 1=1"
    args = []
    if school:
        sql += " AND school=?"
        args.append(school)
    if grade:
        sql += " AND grade=?"
        args.append(grade)
    if exam_date:
        sql += " AND exam_date=?"
        args.append(exam_date)
    if stage:
        sql += " AND stage=?"
        args.append(stage)
    if keyword:
        like = "%" + keyword + "%"
        sql += " AND (name LIKE ? OR id_card LIKE ? OR test_no LIKE ?)"
        args += [like, like, like]
    sql += " ORDER BY exam_date DESC, grade, school, class_name, name"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["exam_label"] = helpers.record_label(d)
        d["grade_display"] = helpers.grade_display(d.get("grade"))
        d["stage_sem"] = ((d.get("stage") or "") + (d.get("semester") or "")) or "—"
        out.append(d)
    return out


def fetch_daily_by_card(id_card):
    """按身份证号取该生全部日常考核记录（查询页用）。"""
    card = (id_card or "").strip()
    if not card:
        return []
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM daily_scores WHERE id_card=? ORDER BY exam_date DESC",
            (card,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["exam_label"] = helpers.record_label(d)
        d["stage_sem"] = ((d.get("stage") or "") + (d.get("semester") or "")) or "—"
        out.append(d)
    return out


def count_daily() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM daily_scores").fetchone()["c"]


# ==================== 专项技能体测（V4.1.0） ====================
SKILL_UPDATE_FIELDS = ["test_no", "name", "school", "class_name", "gender", "grade",
                       "exam_date", "score", "exempt"]


def skill_existing_cards() -> set:
    """已有专项技能记录的学生身份证号集合。"""
    with get_conn() as conn:
        rows = conn.execute("SELECT id_card FROM skill_scores").fetchall()
    return {helpers.normalize_id_card(r["id_card"]) for r in rows if r["id_card"]}


def upsert_skill(rows, overwrite=True):
    """写入专项技能成绩。每人一条（id_card 唯一）。返回 (新增, 覆盖, 跳过)。"""
    ts = now_str()
    ins = upd = skip = 0
    with get_conn() as conn:
        for r in rows:
            card = helpers.normalize_id_card(r.get("id_card"))
            if not card:
                skip += 1
                continue
            vals = [r.get(f, "") or "" for f in SKILL_UPDATE_FIELDS]
            manual = 1 if str(r.get("manual") or "0") in ("1", "true", "True") else 0
            exist = conn.execute("SELECT id FROM skill_scores WHERE id_card=?",
                                 (card,)).fetchone()
            if exist:
                if not overwrite:
                    skip += 1
                    continue
                sets = ", ".join("%s=?" % f for f in SKILL_UPDATE_FIELDS)
                conn.execute("UPDATE skill_scores SET %s, manual=?, updated_at=?"
                             " WHERE id=?" % sets, vals + [manual, ts, exist["id"]])
                upd += 1
            else:
                cols = ", ".join(["id_card"] + SKILL_UPDATE_FIELDS +
                                 ["manual", "created_at", "updated_at"])
                marks = ", ".join(["?"] * (len(SKILL_UPDATE_FIELDS) + 4))
                conn.execute("INSERT INTO skill_scores(%s) VALUES(%s)" % (cols, marks),
                             [card] + vals + [manual, ts, ts])
                ins += 1
    return ins, upd, skip


def _decorate_skill(rows):
    out = []
    for r in rows:
        d = dict(r)
        d["grade_display"] = helpers.grade_display(d.get("grade"))
        d["exam_label"] = helpers.record_label(d)
        d["stage_sem"] = "初三下学期"
        out.append(d)
    return out


def fetch_skill(school="", grade="", exam_date="", keyword=""):
    sql = "SELECT * FROM skill_scores WHERE 1=1"
    args = []
    if school:
        sql += " AND school=?"
        args.append(school)
    if grade:
        sql += " AND grade=?"
        args.append(grade)
    if exam_date:
        sql += " AND exam_date=?"
        args.append(exam_date)
    if keyword:
        like = "%" + keyword + "%"
        sql += " AND (name LIKE ? OR id_card LIKE ? OR test_no LIKE ?)"
        args += [like, like, like]
    sql += " ORDER BY grade, school, class_name, test_no"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    return _decorate_skill(rows)


def get_skill_by_card(id_card):
    card = helpers.normalize_id_card(id_card or "")
    if not card:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM skill_scores WHERE id_card=?", (card,)).fetchone()
    if not row:
        return None
    return _decorate_skill([row])[0]


def update_skill(record_id: int, values: dict) -> None:
    fields = [f for f in ("score", "exempt", "exam_date", "grade") if f in values]
    if not fields:
        return
    sets = ", ".join("%s=?" % f for f in fields)
    with get_conn() as conn:
        conn.execute("UPDATE skill_scores SET %s, updated_at=? WHERE id=?" % sets,
                     [values[f] or "" for f in fields] + [now_str(), record_id])


def delete_skill(record_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM skill_scores WHERE id=?", (record_id,))


def delete_skill_by_exam_date(exam_date: str) -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM skill_scores WHERE exam_date=?", (exam_date,))
        return cur.rowcount or 0


def count_skill() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM skill_scores").fetchone()["c"]


def list_skill_dates():
    with get_conn() as conn:
        rows = conn.execute("SELECT exam_date d FROM skill_scores WHERE exam_date<>''"
                            " GROUP BY exam_date ORDER BY exam_date").fetchall()
    return [r["d"] for r in rows]


def delete_daily(record_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM daily_scores WHERE id=?", (record_id,))


def update_daily(record_id: int, values: dict) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE daily_scores SET score=?, remark=?, updated_at=? WHERE id=?",
                     (str(values.get("score", "") or ""), values.get("remark", ""),
                      now_str(), record_id))


# ==================== 统计 ====================
# ==================== 完整成绩档案核查（V2.1.2） ====================
def _student_stage_sets(school="", grade=""):
    """
    批量统计每名学生已有的成绩时期。
    返回 (sport_map, daily_map)：test_no -> set(初X)，test_no -> set(初X上/下学期)。
    规则：成绩为 0 视为已存在；体测成绩的「免考」不为空也算已存在；
          但免考栏写「休学」「转学」表示该期没有成绩，按缺失处理；
          成绩与免考都为空同样视为未录入。
    """
    students = list_students(school=school, grade=grade, limit=1000000)
    info = {r["test_no"]: dict(r) for r in students}
    if not info:
        return {}, {}, set()

    sport_map = {no: set() for no in info}
    daily_map = {no: set() for no in info}

    with get_conn() as conn:
        score_rows = conn.execute(
            "SELECT test_no, exam_date, total_score, exempt, stage FROM scores").fetchall()
        daily_rows = conn.execute(
            "SELECT id_card, exam_date, grade, stage, semester, score FROM daily_scores"
        ).fetchall()

    for r in score_rows:
        stu = info.get(r["test_no"])
        if not stu:
            continue
        # 有分数，或标了免考（如“残疾免考”），都算该次体测已完成；
        # 但“休学 / 转学”表示该期没有成绩 -> 算缺失
        exempt = (r["exempt"] or "").strip()
        if helpers.is_absent_exempt(exempt):
            continue
        if (r["total_score"] or "").strip() == "" and exempt == "":
            continue                      # 分数与免考都为空 = 不存在
        stage = helpers.clean_text(r["stage"]) or helpers.stage_of(stu.get("grade"),
                                                                  r["exam_date"])
        if stage:
            sport_map[stu["test_no"]].add(stage)

    card_to_nos = {}
    for no, stu in info.items():
        card = helpers.normalize_id_card(stu.get("id_card") or "")
        if card:
            card_to_nos.setdefault(card, []).append(no)

    for r in daily_rows:
        if (r["score"] or "").strip() == "":
            continue                      # 空成绩 = 不存在
        card = helpers.normalize_id_card(r["id_card"] or "")
        for no in card_to_nos.get(card, []):
            stu = info[no]
            stage = helpers.stage_of(stu.get("grade") or r["grade"], r["exam_date"])
            if not stage:
                continue
            sem = helpers.semester_of(r["exam_date"])
            if sem:
                daily_map[no].add(stage + sem)
    # 专项技能：得分非空（含 0）即视为有成绩
    skill_set = set()
    with get_conn() as conn:
        skill_rows = conn.execute(
            "SELECT test_no, id_card, score FROM skill_scores").fetchall()
    for r in skill_rows:
        if (r["score"] or "").strip() == "":
            continue
        no = r["test_no"]
        if no not in info:
            card = helpers.normalize_id_card(r["id_card"] or "")
            for n in card_to_nos.get(card, []):
                skill_set.add(n)
            continue
        skill_set.add(no)
    return sport_map, daily_map, skill_set


def find_archive_gaps(school="", grade="", items=None, test_nos=None):
    """
    找出缺少指定成绩项目的学生。
    items: config.ARCHIVE_ITEMS 的子集（缺省用全部 9 项）。
    返回 (gap_rows, stats)：
      gap_rows = [{'test_no','name','grade_display','class_name','school','id_card',
                   'missing_keys':[...], 'missing_labels':[...], 'missing_count'}]
      stats = {'students': 总人数, 'checked': 检查项数, 'missing_students': 缺失人数}
    """
    need = list(items) if items else list(config.ARCHIVE_ITEMS)
    sport_map, daily_map, skill_set = _student_stage_sets(school=school, grade=grade)
    students = list_students(school=school, grade=grade, limit=1000000)
    if test_nos is not None:
        allowed = set(test_nos)
        students = [s for s in students if s["test_no"] in allowed]

    gaps = []
    for stu in students:
        no = stu["test_no"]
        present_sport = sport_map.get(no, set())
        present_daily = daily_map.get(no, set())
        missing = []
        for item in need:
            if item["kind"] == "sport":
                ok = item["stage"] in present_sport
            elif item["kind"] == "skill":
                ok = no in skill_set
            else:
                ok = (item["stage"] + item["semester"]) in present_daily
            if not ok:
                missing.append(item)
        if not missing:
            continue
        gaps.append({
            "test_no": no, "name": stu["name"] or "",
            "grade": helpers.normalize_grade(stu["grade"]),
            "grade_display": helpers.grade_display(stu["grade"]),
            "class_name": stu["class_name"] or "", "school": stu["school"] or "",
            "id_card": stu["id_card"] or "", "gender": stu["gender"] or "",
            "missing_keys": [m["key"] for m in missing],
            "missing_labels": [m["type"] + " " + m["label"] for m in missing],
            "missing_count": len(missing),
        })
    gaps.sort(key=lambda g: (-g["missing_count"], g["grade"], g["school"],
                             g["class_name"], g["test_no"]))
    stats = {"students": len(students), "checked": len(need), "missing_students": len(gaps)}
    return gaps, stats


def summary() -> dict:
    with get_conn() as conn:
        students = conn.execute("SELECT COUNT(*) c FROM students").fetchone()["c"]
        scores = conn.execute("SELECT COUNT(*) c FROM scores").fetchone()["c"]
        daily = conn.execute("SELECT COUNT(*) c FROM daily_scores").fetchone()["c"]
        schools = conn.execute("SELECT COUNT(DISTINCT school) c FROM students "
                               "WHERE school<>''").fetchone()["c"]
        classes = conn.execute(
            "SELECT COUNT(DISTINCT school||'-'||grade||'-'||class_name) c FROM students"
        ).fetchone()["c"]
        years = [r["exam_date"] for r in conn.execute(
            "SELECT DISTINCT exam_date FROM scores WHERE exam_date<>'' ORDER BY exam_date")]
    return {
        "students": students, "scores": scores, "daily": daily,
        "schools": schools, "classes": classes, "years": years,
        "latest_year": helpers.format_exam_date(years[-1]) if years else "—",
    }


def last_backup_time() -> str:
    items = list_backups()
    return items[0][2] if items else "暂无备份"
