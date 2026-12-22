"""설정 옮기기: 테마·글꼴·스티커·위쪽 그림·앱 아이콘 같은 꾸밈을 파일 하나로 내보내고 다른 PC에서 불러온다.
할일, 연동 키, 창 위치처럼 그 PC에만 맞는 것은 넣지 않는다."""
import json
import zipfile
from pathlib import Path

FOLDERS = ("stickers", "cover")
FILES = ("icon.ico",)
SKIP = {"sync_cursor", "sync_project", "started", "place", "place_mini", "update_seen", "update_skip", "due_told", "autostart", "version"}
MARK = "egg-todo-settings"


def export(store, target):
    folder = store.folder
    values = {k: json.loads(v) for k, v in store.db.execute("SELECT key, value FROM settings") if k not in SKIP}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("settings.json", json.dumps({"kind": MARK, "folder": str(folder), "values": values}, ensure_ascii=False, indent=1))
        for name in FOLDERS:
            for f in sorted((folder / name).glob("*")):
                if f.is_file():
                    z.write(f, f"{name}/{f.name}")
        for name in FILES:
            if (folder / name).is_file():
                z.write(folder / name, name)


def load(store, source):
    """불러온다. 그림 파일은 이 PC의 데이터 폴더로 풀고, 설정 안의 경로를 이 PC에 맞게 고친다."""
    folder = store.folder
    with zipfile.ZipFile(source) as z:
        head = json.loads(z.read("settings.json"))
        if head.get("kind") != MARK:
            raise ValueError("에그투두 설정 파일이 아닙니다.")
        for info in z.infolist():
            parts = Path(info.filename).parts
            ok = (len(parts) == 2 and parts[0] in FOLDERS) or (len(parts) == 1 and parts[0] in FILES)
            if not ok or info.is_dir() or ".." in parts:
                continue
            out = folder.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(info))
    old = head.get("folder", "")

    def fix(v):
        if isinstance(v, str) and old and v.startswith(old):
            rest = Path(v[len(old):].lstrip("/\\").replace("\\", "/"))
            return str(folder.joinpath(*rest.parts))
        if isinstance(v, list):
            return [fix(x) for x in v]
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        return v

    for k, v in head["values"].items():
        if k not in SKIP:
            store.set(k, fix(v))
