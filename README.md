# NEEDLE — 카탈로그/개인기록 분리판

## Windows 빠른 실행
Node.js 20.19+ 또는 22.12+ 권장. 압축 해제한 NEEDLE 폴더에서 PowerShell:
```powershell
npm.cmd ci
npm.cmd run dev
```
안내 주소로 접속. 종료 Ctrl+C. Python 없이도 포함된 카탈로그로 실행됩니다.
`dist/index.html` 직접 열기 불가. 이전 단일 HTML은 오래된 버전이라 제거했습니다.

## 음악 추가/변경
Python 3.10+ 권장:
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe python/catalog.py build
```
1. data/source/albums.csv에 album_id,title,artist,genre,year 등을 추가. 기존 헤더 유지, UTF-8 CSV 사용. 연도는 현재 필수 양의 정수(2100 이하).
2. tracks.csv에 track_id,album_id,title,position,duration_ms 추가. duration_ms는 빈칸 가능. album_id는 작품 ID, position은 앨범 내 고유 순서.
3. album_features.csv에 album_id,feature_id,value 추가. 값은 0~1, 빈칸/행 없음은 미측정. 같은 조합 중복 금지.
4. 개별 곡 분석은 track_features.csv에 track_id,feature_id,value 입력. 앨범 특성을 자동 상속하지 않음.
5. python/catalog.py build 실행 후 브라우저 새로고침. 배포판 갱신은 npm.cmd run build.
ID는 영구 식별자로 유지하세요. 제목 수정 때문에 ID를 바꾸면 평가 연결이 끊깁니다. 곡 ID는 `앨범-t0` 규칙을 강제하지 않습니다.
CSV 쉼표/개행은 CSV 인용 규칙 준수. tags는 | 구분. 실제 음원은 포함하지 않음.

## 특성 확장
feature_definitions.json의 features 배열에 id,label,min:0,max:1,enabled,weight,description 추가. version을 올리고 CSV에 값을 입력한 뒤 build.
기본: energy/mood(데모값 있음), acoustic/vocal/rhythm/warmth(미측정 슬롯).
특성 ID 의미를 바꾸기보다는 새 ID를 만들고 이전 항목 enabled:false 권장. 가중치 0은 비교 제외.
검색의 '특성으로 찾기' UI는 정의에서 자동 생성. 가중 절대거리/가중 코사인 지원. 공통 차원 수가 적은 비교는 과대평가될 수 있으므로 표시된 차원 수를 확인하세요. 영벡터/공통값 없음은 코사인 점수 없음.

## 저장 구조
- data/source: 사람이 편집하는 원본 CSV/JSON (진실의 원천)
- python/catalog.py: pandas 검증, SQLite/NumPy/JSON 생성, SQLite 검색
- data/generated/catalog.sqlite: 분석/로컬 SQL 조회용. 브라우저가 직접 열지 않음
- data/generated/*vectors.npy, *manifest.json: 순서/특성 버전 포함 NumPy 배열. 결측 NaN
- public/data/catalog.json: 읽기 전용 웹 배포 카탈로그. 개인정보 없음
- src/data/catalogRepository.mjs: 앱 카탈로그 로딩/검색/유사도 경계
- src/data/userRepository.mjs: 개인기록 저장/이전/내보내기 경계
- src/data/tasteProfile.mjs: 평가로부터 재계산하는 파생 취향. 별도 원본 저장하지 않음
- python/analyze.py: NumPy/pandas 분석 보조

SQLite는 생성 결과이므로 직접 수정하면 다음 build에서 덮어씁니다. CSV 여러 개를 앱이 직접 읽지 않고 검증된 JSON을 읽습니다. Python 서버는 필요 없습니다. 현재 JSON 전체 로딩/클라이언트 검색이며 대규모 서버 검색/페이지네이션 미구현입니다.

## 개인화 데이터
localStorage needle-user-db-v3에 user,preferences,context,ratings,reviews,bookmarks,recommendationFeedback,playlists,playlistItems를 구분 저장. 플레이리스트 항목에 position. 카탈로그 본문은 저장하지 않음.
온보딩 seedAlbumIds/평가와 오늘의 날씨/장소는 별도. 현재 선택 슬라이더는 일시 UI 상태입니다. featureTargets 자리는 있으나 사용자 목표값 영구 저장 UI는 미적용.
기존 needle-prototype-v1의 version 1/2는 같은 도메인/포트의 브라우저에서 자동 변환. 이전 원본 키는 초기화 전까지 유지. 기록 오류 시 자동 삭제/덮어쓰기하지 않고 오류 표시. 카탈로그 제거 음악의 기록은 숨기되 내보내기에 보존.
별점 수정은 리뷰와 독립. 설정에서 JSON 내보내기. JSON 재가져오기 UI는 미구현. 로그인/서버 저장/다기기 동기화/공유 권한은 미구현. 로컬 user_id는 인증이 아닙니다.

## 검색/분석
```powershell
.\.venv\Scripts\python.exe python/catalog.py search --query 재즈
.\.venv\Scripts\python.exe python/analyze.py
.\.venv\Scripts\python.exe python/analyze.py --user-export needle-records.json
```
검색은 앨범명/아티스트/장르/연도/곡명. UI Unicode 정규화 지원. SQLite LIKE 기반이 아닌 부분문자 검색이며 대규모 전문검색 아님.
Python 분석은 3점 중립의 signed profile 실험, UI는 기존 양의 평가/온보딩 평균 취향과 저평가 감점을 유지합니다. 둘은 같은 추천 알고리즘이라고 주장하지 않습니다. 메인 추천은 energy/mood/장르/태그 규칙, 코사인은 별도 검색 실험입니다. 새로운 특성이 메인 추천에 자동 포함되지는 않습니다.

## 검증
```powershell
node tests/domain.test.mjs
node tests/data.test.mjs
py -m unittest discover -s python -p "test_*.py"
npm.cmd run build
node tests/smoke.cjs
```
검증 결과는 VERIFICATION.txt와 REPORT.md. 실제 브라우저/모바일/스크린리더/외부 API는 별도 검증 필요.
모든 12개 앨범/48곡/아트워크는 가상 데모. 네트워크 음악 수집이나 Spotify 분석은 하지 않습니다. 외부 목록 CSV/JSON 가져오기 기능 유지, URL 직접 연동 서버는 미포함.
