# 작업 노트 (Claude용)

이 저장소에서 작업을 이어갈 때 먼저 읽는 파일. 공개 저장소라서 키·비밀번호·개인 연락처는 적지 않는다.
짝꿍 앱 토마토 캘린더(github.com/mysunshinedying/tomato-calendar)의 `CLAUDE.md`에 공통 방침(말투, 보안, 릴리스 방식)이 더 자세히 있다.

## 사용자와 일하는 방식
- 한국어, 존댓말 섞인 편한 말투(반말로만 말하지 않는다. 사용자가 반말을 싫어함). 짧고 솔직하게. 안 되는 건 "안 된다"고만 하고 다른 핑계를 대지 않는다.
- 사용자가 따로 부탁하기 전에는 말의 단위·문장 정확성을 지적하지 않는다.
- 느린 앱을 아주 싫어한다. Python(PySide6)으로 만든다. node는 쓰지 않는다.
- 사용자가 GitHub에서 README를 직접 고치기도 한다(예: "AI인 Claude를 사용하여…" 문장). 커밋 전에 항상 `git pull` 하고 그대로 둔다.
- 요청에 "ㄱㄹ"라고 하면 그 항목은 빼자는 뜻으로 받았다가, 나중에 다시 해달라고 해서 만든 적이 있다. 애매하면 짧게 되묻는다.

## 꼭 지킬 것
- Firebase 서비스 계정 키(.json)는 저장소·채팅에 올리지 않는다. 사용자 PC의 할일 폴더에 있는 credentials.json은 열지 않는다.
- 릴리스 공개(Publish)는 사용자가 한다. Claude는 초안(draft)까지만 만든다. 이 환경에서는 초안을 지우거나 고칠 권한이 없다.

## 구조
- `mytodo/` 앱. `view.py`(창, 미니 모드, 최소화, 화면 끝에 붙기), `listview.py`(목록: 고정, 끌어서 순서 바꾸기, 하위 할일), `store.py`(SQLite, 백업 14일치, 백업에서 되살리기), `sync.py`(Firestore), `settings.py`, `transfer.py`(꾸밈 설정 내보내기·불러오기, .eggtodo), `win.py`(윈도우 API: 끝에 붙기 WM_MOVING, 최소화), `updater.py`.
- `packaging/` 설치 파일(임베디드 Python 3.12 + PySide6, C 런처, NSIS). `app.json`의 version이 앱 버전.

## 동기화 규칙
- todos 문서: id, parent, title, memo, due, done, done_at, archived, created, updated, deleted, pin, rank. 늦게 고친 쪽(updated)이 이긴다.
- pin(고정)·rank(끌어서 정한 순서)는 1.0.4에서 더했다. 예전 버전이 그 할일을 고치면 두 값이 풀린다. 여러 PC를 쓰면 모두 같은 버전으로.
- 순서: 고정 → 마감일 → rank(없으면 만든 시각). 끌어서 옮기기는 고정 여부·마감일·완료 여부가 같은 할일끼리만.

## 시험
- `QT_QPA_PLATFORM=offscreen`으로 창을 띄워 그림을 찍고, 마우스 이벤트를 직접 보내 확인.
- 윈도우 동작(끝에 붙기, 최소화)은 Wine + Xvfb에서 확인했다. 설치·업데이트는 GitHub Actions의 `packaging/check.ps1`.

## 릴리스
- `packaging/app.json` 버전 올리기 → push → Actions의 release.yml을 `workflow_dispatch`, version 입력 → 초안 → 사용자가 Publish.
- 릴리스 설명은 "새 기능 / 고친 점 / 알아두기" 형식의 한국어로 정리해서 사용자에게 준다.

## 지금 상태 (2026-12-23)
- 공개된 최신: v1.0.4 (고정, 끌어서 순서, 마감 전날·당일 알림, 백업에서 되살리기, 설정 옮기기, 업데이트 창 맨 위).
- v1.0.5 초안: 작업 표시줄에 안 보이기 옵션, 미니모드일 때는 늘 작업 표시줄에서 숨김(WS_EX_TOOLWINDOW). 숨긴 창은 최소화 대신 트레이로 숨긴다.
- 남은 초안 v1.0.3, v1.0.0은 사용자가 지우면 된다.

## 할 일
- (없음)

## 하지 않기로 한 것
- 입력할 때 마감일을 같이 쓰기 (직관성이 떨어진다고 함).
- 하위 할일 묶음 저장 (별로라고 함).
- 토마토 캘린더에 에그투두 마감 표시 (안 하기로 함).
