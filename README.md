# 에그투두
<img width="346" height="352" alt="image" src="https://github.com/user-attachments/assets/c476dc3f-562b-4795-b97d-a89c06ef5ae4" />


작고 가벼운 윈도우용 할일 목록 앱입니다.

## 설치

1. [최신 버전](https://github.com/mysunshinedying/egg-todo/releases/latest)에서 `EggTodo_Setup_….exe`를 받습니다. (exe가 막히면 zip을 받아 압축을 풀어주세요.)
2. 실행해서 설치합니다. 윈도우 10/11 64비트용이고, 파이썬은 없어도 됩니다.

아직 전자서명이 없어서 "Windows의 PC 보호" 창이 뜰 수 있습니다. 위 주소에서 받은 파일이면 **추가 정보 → 실행**을 누르면 됩니다.

새 버전이 나오면 앱이 알려주고, 원할 때 업데이트할 수 있습니다.

## 할 수 있는 것

- 하위 할일, 마감일, 메모 (메모 속 링크는 누르면 열림)
- 할일 맨 위에 고정, 끌어서 순서 바꾸기
- 마감 전날과 당일에 윈도우 알림
- 미니모드: 가장 급한 할일 하나만 작게
- 작업 표시줄에 안 보이기 (미니모드일 때는 늘 안 보임)
- 화면 끝이나 작업 표시줄 위로 끌면 딱 붙기, 최소화
- 일코 모드: 그림을 숨기고 회색 업무용 화면으로
- 끝낸 할일은 하루 뒤 보관함으로
- 앱 아이콘을 내 그림으로 바꾸기
- 백업(하루 한 번, 14일치)에서 되살리기, 꾸밈 설정을 다른 PC로 옮기기
- 테마 8개와 커스텀 테마, 위쪽 그림, 스티커, 화면·글자 크기 조절

## 여러 기기에서 쓰기

본인의 무료 Firebase 프로젝트를 연결하면 됩니다.

- Firestore 데이터베이스를 [firebase 콘솔](https://console.firebase.google.com/)로 들어가 프로젝트를 생성한 뒤 **데이터베이스 및 스토리지 → Firestore → 데이터베이스 생성**으로 생성합니다.
- 이후 프로젝트 설정 → 서비스 계정 → **새 비공개 키 생성**으로 받은 `.json` 파일을 앱에서 고르세요. **이 파일이 있으면 누구나 내용을 볼 수 있으니 다른 사람에게 보내거나 올리지 마세요.**

## 개인정보

- 적은 내용은 내 컴퓨터(`%APPDATA%`)에만 저장됩니다. 만든 사람에게는 아무것도 전송되지 않습니다.
- 연동을 켰을 때만 본인의 Firebase로 내용을 보냅니다.
- 새 버전이 있는지 하루에 한 번쯤 GitHub에 물어봅니다.

## 직접 만들기

파이썬 3.12(x64), NSIS, MinGW-w64가 있는 윈도우에서:

```
python packaging/build.py
```

코드만 바로 실행하려면 `pip install PySide6-Essentials` 뒤에 `python app.pyw`를 실행하세요.

## 만든 사람

[@mysunshinedying](https://github.com/mysunshinedying)

개발은 Claude를 통해 바이브코딩으로 만들었습니다. 유지보수는 정기적으로 이루어질 예정입니다.

버그는 Issues나 앱의 프로그램 정보에 있는 메일로 알려주세요.

## 라이선스

코드는 [MIT](LICENSE)입니다. 아이콘은 [Phosphor Icons](https://phosphoricons.com) (MIT), 글꼴은 [SUIT](https://sun.fo/suit) (OFL 1.1)입니다. 전체 목록은 [licenses](licenses)에 있습니다.
