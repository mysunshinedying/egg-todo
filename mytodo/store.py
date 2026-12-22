"""할일 저장소(SQLite). 한 줄을 고치면 그 줄만 바뀐다. 동기화용 수정시각·삭제표시를 함께 둔다."""
import datetime as dt
import json
import sqlite3
import time
import uuid
from pathlib import Path

FIELDS = ("id", "parent", "title", "memo", "due", "done", "done_at", "archived", "created", "updated", "deleted", "pin", "rank")
BLANK = dict(parent="", title="", memo="", due="", done=0, done_at=0.0, archived=0, created=0.0, updated=0.0, deleted=0, pin=0, rank=0.0)
DAY = 24 * 3600


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "todo.db"
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS todos(
                id TEXT PRIMARY KEY, parent TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '',
                due TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0, done_at REAL NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, updated REAL NOT NULL,
                deleted INTEGER NOT NULL DEFAULT 0, dirty INTEGER NOT NULL DEFAULT 1, folded INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        have = {r[1] for r in self.db.execute("PRAGMA table_info(todos)")}
        with self.db:  # 나중에 더한 칸: 고정, 직접 정한 순서
            if "pin" not in have:
                self.db.execute("ALTER TABLE todos ADD COLUMN pin INTEGER NOT NULL DEFAULT 0")
            if "rank" not in have:
                self.db.execute("ALTER TABLE todos ADD COLUMN rank REAL NOT NULL DEFAULT 0")
        self.on_change = None
        self.undo_stack = []

    # ── 설정 ──
    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))

    # ── 읽기 ──
    def row(self, todo_id):
        r = self.db.execute(f"SELECT {','.join(FIELDS)} FROM todos WHERE id=?", (todo_id,)).fetchone()
        return dict(zip(FIELDS, r)) if r else None

    def family(self, todo_id):
        rows = self.db.execute(f"SELECT {','.join(FIELDS)} FROM todos WHERE deleted=0 AND (id=? OR parent=?)", (todo_id, todo_id))
        return [dict(zip(FIELDS, r)) for r in rows]

    def tree(self, archived=False):
        """[(할일, [하위 할일]), ...]. 고정한 것이 먼저, 그다음 마감일이 가까운 순.
        마감일이 같은 것끼리는 끌어서 정한 순서, 정한 적이 없으면 만든 순."""
        roots, kids = [], {}
        for r in self.db.execute(f"SELECT {','.join(FIELDS)}, folded FROM todos WHERE deleted=0 ORDER BY created, rowid"):
            row = dict(zip(FIELDS + ("folded",), r))
            (kids.setdefault(row["parent"], []) if row["parent"] else roots).append(row)
        out = [(r, kids.get(r["id"], [])) for r in roots if bool(r["archived"]) == archived]
        if archived:
            return sorted(out, key=lambda x: -x[0]["done_at"])
        return sorted(out, key=self.order)

    @staticmethod
    def order(item):
        r = item[0]
        return (-r["pin"], r["due"] or "9999", r["rank"] or r["created"], r["created"])

    @staticmethod
    def same_group(a, b):
        """끌어서 순서를 바꿀 수 있는 사이: 고정 여부와 마감일이 같은 할일끼리."""
        return a["pin"] == b["pin"] and a["due"] == b["due"] and a["done"] == b["done"]

    def reorder(self, ids):
        """같은 묶음 안의 할일 순서를 ids 순서로 정한다."""
        rows = [self.row(i) for i in ids]
        return self.change([dict(r, rank=float(n + 1)) for n, r in enumerate(rows) if r])

    def due_soon(self, today):
        """마감이 오늘이거나 내일인, 아직 안 끝낸 할일 (하위 할일 포함)."""
        days = (today.isoformat(), (today + dt.timedelta(days=1)).isoformat())
        rows = self.db.execute(f"SELECT {','.join(FIELDS)} FROM todos WHERE deleted=0 AND archived=0 AND done=0 AND due IN (?,?)", days)
        return [dict(zip(FIELDS, r)) for r in rows]

    # ── 쓰기 ──
    def _write(self, rows):
        names = FIELDS + ("dirty",)
        with self.db:
            self.db.executemany(
                f"INSERT INTO todos({','.join(names)}) VALUES({','.join('?' * len(names))}) "
                f"ON CONFLICT(id) DO UPDATE SET {','.join(f'{n}=excluded.{n}' for n in names[1:])}",
                [[r[f] for f in FIELDS] + [1] for r in rows])
        if self.on_change:
            self.on_change()

    def change(self, rows, remember=True):
        """바뀐 줄들을 한 번에 저장한다. 되돌리기도 한 묶음으로 된다."""
        now, todo = time.time(), []
        for r in rows:
            old = self.row(r["id"])
            if not old or any(old[f] != r[f] for f in FIELDS if f != "updated"):
                todo.append(({f: r[f] for f in FIELDS} | {"updated": now}, old))
        if not todo:
            return False
        if remember:
            self.undo_stack.append([(new["id"], old) for new, old in todo])
            del self.undo_stack[:-100]
        self._write([new for new, _ in todo])
        return True

    def add(self, title, parent=""):
        now = time.time()
        row = dict(BLANK, id=uuid.uuid4().hex, parent=parent, title=title, created=now)
        rows = [row]
        if parent:  # 끝난 할일에 하위를 더하면 다시 할 일이 된다
            top = self.row(parent)
            if top and top["done"]:
                rows.append(dict(top, done=0, done_at=0.0))
        self.change(rows)
        return row["id"]

    def edit(self, todo_id, **changes):
        row = self.row(todo_id)
        return bool(row) and self.change([dict(row, **changes)])

    def toggle(self, todo_id):
        """체크. 위를 끝내면 하위도 끝나고, 하위를 모두 끝내면 위도 끝난다."""
        row, now = self.row(todo_id), time.time()
        on = 0 if row["done"] else 1
        mark = lambda r, v: r if r["done"] == v else dict(r, done=v, done_at=now if v else 0.0)
        if not row["parent"]:
            return self.change([mark(r, on) for r in self.family(todo_id)])
        family = {r["id"]: r for r in self.family(row["parent"])}
        family[todo_id] = mark(row, on)
        top = family.get(row["parent"])
        if top:
            family[top["id"]] = mark(top, int(all(r["done"] for r in family.values() if r["parent"])))
        self.change(list(family.values()))

    def delete(self, todo_id):
        self.change([dict(r, deleted=1) for r in self.family(todo_id)])

    def restore(self, todo_id):
        """보관함에서 꺼낸다. 다시 할 일이 된다."""
        self.change([dict(r, archived=0, done=0, done_at=0.0) if r["id"] == todo_id else r for r in self.family(todo_id)])

    def archive_old(self):
        """끝낸 지 하루가 지난 할일을 보관함으로 옮긴다. 지우지 않는다."""
        if not self.get("archive", True):
            return False
        old = [r["id"] for r, _ in self.tree() if r["done"] and r["done_at"] < time.time() - DAY]
        return self.change([dict(self.row(i), archived=1) for i in old], remember=False)

    def fold(self, todo_id, on):
        with self.db:
            self.db.execute("UPDATE todos SET folded=? WHERE id=?", (int(on), todo_id))

    def undo(self):
        if not self.undo_stack:
            return False
        now, rows = time.time(), []
        for todo_id, before in self.undo_stack.pop():
            rows.append(dict(before or dict(self.row(todo_id), deleted=1), updated=now))
        self._write(rows)
        return True

    # ── 동기화 ──
    def dirty_rows(self):
        return [dict(zip(FIELDS, r)) for r in self.db.execute(f"SELECT {','.join(FIELDS)} FROM todos WHERE dirty=1")]

    def apply_sync(self, remote, sent, cursor):
        """받은 할일을 반영한다. 화면에 보이는 게 달라졌으면 True."""
        changed, pushed = False, {r["id"]: r["updated"] for r in sent}
        with self.db:
            for r in sent:  # 올리는 사이에 또 고친 것은 다음에 다시 올린다
                self.db.execute("UPDATE todos SET dirty=0 WHERE id=? AND updated=?", (r["id"], r["updated"]))
            for r in remote:
                mine = self.row(r["id"])
                if mine and mine["updated"] > r["updated"]:
                    if pushed.get(r["id"]) != mine["updated"]:
                        self.db.execute("UPDATE todos SET dirty=1 WHERE id=?", (r["id"],))
                    continue
                if mine and mine["updated"] == r["updated"]:
                    self.db.execute("UPDATE todos SET dirty=0 WHERE id=?", (r["id"],))
                    continue
                names = FIELDS + ("dirty",)
                self.db.execute(f"INSERT INTO todos({','.join(names)}) VALUES({','.join('?' * len(names))}) "
                                f"ON CONFLICT(id) DO UPDATE SET {','.join(f'{n}=excluded.{n}' for n in names[1:])}",
                                [r[f] for f in FIELDS] + [0])
                changed = True
        self.set("sync_cursor", cursor)
        return changed

    def reset_sync(self):
        with self.db:
            self.db.execute("UPDATE todos SET dirty=1")
        self.set("sync_cursor", None)

    # ── 백업 ──
    def backup(self, keep=14):
        folder = self.folder / "backup"
        folder.mkdir(exist_ok=True)
        target = folder / f"todo-{dt.date.today():%Y%m%d}.db"
        if target.exists() or not self.db.execute("SELECT 1 FROM todos LIMIT 1").fetchone():
            return
        part = target.with_suffix(".part")
        copy = sqlite3.connect(part)
        try:
            self.db.backup(copy)
        finally:
            copy.close()
        part.replace(target)
        for old in sorted(folder.glob("todo-*.db"))[:-keep]:
            old.unlink(missing_ok=True)

    def backups(self):
        """[(날짜, 파일), ...] 최근 것부터."""
        out = []
        for f in sorted((self.folder / "backup").glob("todo-*.db"), reverse=True):
            try:
                out.append((dt.datetime.strptime(f.stem[5:], "%Y%m%d").date(), f))
            except ValueError:
                pass
        return out

    def read_backup(self, path):
        """백업 파일의 할일들. 예전 버전 백업이면 없는 칸은 기본값."""
        db = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        try:
            have = [r[1] for r in db.execute("PRAGMA table_info(todos)")]
            names = [f for f in FIELDS if f in have]
            return [dict(BLANK, **dict(zip(names, r))) for r in db.execute(f"SELECT {','.join(names)} FROM todos WHERE deleted=0")]
        finally:
            db.close()

    def restore_backup(self, path):
        """백업했던 때의 할일로 되돌린다. 지금 것은 지운 표시만 하므로 되돌리기(Ctrl+Z)로 다시 살릴 수 있다.
        다른 기기와 연동 중이면 그쪽에도 똑같이 반영된다."""
        old = {r["id"]: r for r in self.read_backup(path)}
        rows = [dict(r, deleted=1) for r in self.family_all() if r["id"] not in old]
        rows += list(old.values())
        return self.change(rows)

    def family_all(self):
        return [dict(zip(FIELDS, r)) for r in self.db.execute(f"SELECT {','.join(FIELDS)} FROM todos WHERE deleted=0")]

    def close(self):
        self.db.close()
