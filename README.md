# NEEDLE 1.0

## Windows 빠른 실행
Node.js 20.19+ 또는 22.12+ 권장. 압축 해제한 NEEDLE 폴더에서 PowerShell:
```powershell
npm.cmd ci
npm.cmd run dev
```
안내 주소로 접속. 종료 Ctrl+C. Python 없이도 포함된 카탈로그로 실행됩니다.
`dist/index.html` 직접 열기 불가. 이전 단일 HTML은 오래된 버전이라 제거했습니다.

## 카탈로그 데이터 (Spotify Tracks Dataset)
현재 카탈로그는 공개 데이터셋 [Spotify Tracks Dataset](https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset)(maharshipandya, commit 635b034, 데이터셋 카드 표기 BSD, 원 수집 Spotify Web API)에서 고른 앨범을 Spotify Web API로 보강한 **앨범 440장 · 곡 4,891곡 · 아티스트 749명**입니다(2026-11-24 기준, Spotify 하루 할당량 때문에 273장만 보강, 나머지는 데이터셋 곡만).
원본 CSV(20MB)는 재배포하지 않으므로 git에서 제외(`data/raw/`)했습니다. 다시 변환하려면:
```powershell
mkdir data\raw\spotify_tracks
curl.exe -L -o data\raw\spotify_tracks\dataset.csv https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset/resolve/635b034f69257814eff850a5c2b3346fe458134f/dataset.csv
.\.venv\Scripts\python.exe python/import_spotify.py   # data/source 전체를 다시 씀
.\.venv\Scripts\python.exe python/catalog.py build
```
선정 규칙(`python/import_spotify.py` 상단에 상수로 정의):
1. 곡명·아티스트·앨범명 빈 행, **tempo가 0인 행(157행) 제거**
2. 같은 track_id(여러 장르에 반복 수록)는 1곡으로, 같은 (곡명, 아티스트)의 다른 ID는 인기도가 높은 1곡만 남김
3. 대표 장르가 주요 20개 장르(k-pop, pop, indie, jazz, ambient 등)인 곡이 (앨범명, 아티스트) 기준 3곡 이상인 앨범 선정
4. 앨범 = (앨범명, 첫 아티스트). 선정 앨범의 데이터셋 내 **모든 곡**을 장르와 무관하게 포함하고, 같은 앨범의 같은 곡명은 1곡만
5. 아티스트는 `;`로 나눠 이름(NFKC·대소문자 무시) 기준 1명으로 통합. 앨범 크레딧은 첫 아티스트(+모든 곡에 참여한 아티스트), 피처링은 곡 크레딧(track_artists)에만
6. 상황성 장르(study→집중, chill→느긋하게, sleep, sad, happy, party, romance)는 장르가 아닌 앨범 태그(source=dataset)로 변환. 선정 앨범에는 chill(27장), sad(6장)만 해당
7. 데이터셋에 발매 연도·트랙 번호·앨범 아트가 없음: year는 빈칸, position은 앨범 내 인기도 순, 아트워크는 특성값으로 자동 생성

특성 변환(모두 0~1): energy=energy, mood=valence, acoustic=acousticness, vocal=1−instrumentalness, rhythm=danceability,
tempo·loudness=데이터셋 1~99 백분위(66.4~193.7 BPM, −28.4~−1.6 dB)로 정규화 후 범위 밖은 0/1로 자름.

### Spotify Web API 보강 (전체 수록곡·발매 연도·커버)
데이터셋에는 앨범의 일부 곡만 있고 연도·커버가 없어 Spotify Web API로 보강합니다.
1. https://developer.spotify.com/dashboard 에서 앱 생성(Web API 선택, Redirect URI는 `http://127.0.0.1:8888/callback`). 2026-02 이후 개발자 모드 앱은 **소유자 Spotify Premium 필요**.
2. 루트 `.env`(git 제외)에 `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` 입력. `VITE_` 접두사 금지.
3. 실행 (순서대로):
```powershell
.\.venv\Scripts\python.exe python/enrich_spotify.py check          # 동작 확인 (API 2회)
.\.venv\Scripts\python.exe python/enrich_spotify.py fetch          # 앨범 수록곡·연도·커버 (하루 할당량 초과 시 다음 날 이어받기)
.\.venv\Scripts\python.exe python/import_spotify.py                # 1차 변환 (특성이 없는 곡 목록 생성)
.\.venv\Scripts\python.exe python/fetch_reccobeats.py              # 전체 곡의 ReccoBeats 특성·ISRC (빈 특성 보완 + 데이터셋과 일치도 검증용)
.\.venv\Scripts\python.exe python/import_spotify.py                # 2차 변환 (ReccoBeats 반영 + 남은 결측 대체)
.\.venv\Scripts\python.exe python/catalog.py build
.\.venv\Scripts\python.exe python/impute_experiment.py             # 결측 처리 근거 보고서 → data/generated/imputation_report.md
```
- 매칭: 데이터셋 곡 ID로 `/tracks/{id}`를 조회해 그 곡이 실린 앨범을 찾고(앨범 이름이 같은 것 우선), `/albums/{id}`로 전체 수록곡을 받습니다.
- 응답은 `data/raw/spotify_api/`(git 제외)에 캐시됩니다. 커버는 이미지 파일이 아니라 Spotify 이미지 주소(`cover_url`)만 저장하며, 불러오지 못하면 자동 생성 아트워크로 대체합니다.

### 오디오 특성 결측 처리
Spotify 오디오 특성 API가 막혀 있어, 새로 추가된 곡의 특성은 아래 순서로 채웁니다. `track_features.source`에 출처를 기록합니다.
1. **dataset**: 원본 데이터셋에 같은 곡(같은 Spotify ID, 또는 같은 곡명+첫 아티스트)이 있으면 그 값
2. **reccobeats**: [ReccoBeats](https://reccobeats.com) API의 실측값(키 불필요). 데이터셋과 겹치는 곡에서 평균 절대차 0.001 수준으로 사실상 같은 값임을 검증
3. **imputed-album → imputed-artist → imputed-genre → imputed-global**: 그래도 없으면 실측값만으로 계산한 같은 앨범(없으면 아티스트, 장르, 전체) 평균. leave-one-out 실험에서 전체 평균 대비 오차를 32~71% 줄임
- **tempo는 대체하지 않습니다**(결측 유지). 그룹 평균의 개선이 약 3%로, 기준(10%) 미만입니다.
- **앨범 특성은 실측값만의 평균**입니다. 대체값을 섞으면 앨범 평균으로 만든 값이 다시 앨범 평균에 들어가는 순환이 생기기 때문입니다.
- 화면의 곡 목록에는 대체값을 쓴 곡에 "특성 추정값"을 표시합니다. 대체값은 평균이라 분산이 작아지는(분포가 가운데로 몰리는) 한계가 있어, 곡 단위 분석에서는 source로 걸러 쓰세요.
- 아티스트는 Spotify 아티스트 ID 기준으로 구분합니다(동명이인 구분). 캐시가 없으면 데이터셋만으로 변환합니다.

## 음악 추가/변경
Python 3.10+ 권장:
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe python/catalog.py validate   # 검증만
.\.venv\Scripts\python.exe python/catalog.py build      # 검증 + 생성
```
data/source 파일(모두 UTF-8 CSV, 헤더 고정):

| 파일 | 컬럼 | 비고 |
|---|---|---|
| artists.csv | artist_id,name,spotify_id | spotify_id는 빈칸 가능, 채우면 중복 금지 |
| albums.csv | album_id,title,year,primary_genre,description,cover_url,spotify_id,source,license,verification | year는 1~2100 정수 또는 빈칸(미상). cover_url은 https 주소 또는 빈칸 |
| album_artists.csv | album_id,artist_id,position | 앨범 크레딧. 앨범마다 1명 이상. 피처링은 track_artists에만 |
| tracks.csv | track_id,album_id,title,position,duration_ms,isrc | Spotify에서 온 곡은 track_id = Spotify 곡 ID. position은 앨범 안에서 고유. duration_ms·isrc 빈칸 가능(ISRC는 중복 허용) |
| track_artists.csv | track_id,artist_id,position | 선택. 곡별 크레딧(피처링 포함). 없으면 앨범 아티스트를 사용 |
| track_features.csv | track_id,source,<특성 ID 열…> | **곡당 한 줄**. 특성 열은 feature_definitions 순서와 같아야 함. 값 0~1, 빈칸 = 미측정. source는 dataset/reccobeats/manual/imputed-* |
| tags.json | tags[id,label,group], contexts.places/weather | 태그 어휘와 날씨·장소→태그 대응. UI 칩이 여기서 생성됨 |
| album_tags.csv | album_id,tag_id,source | source는 manual/lastfm/dataset. tag_id는 tags.json에 있어야 함 |
| album_style.csv | album_id,color,color2,shape | 선택. 없는 앨범은 mood/energy로 색, ID 해시로 모양을 자동 생성 |

**앨범 특성은 직접 입력하지 않습니다.** build가 수록곡 track_features의 평균으로 집계하고(featureSupport에 사용된 곡 수 기록), 값 있는 곡이 없으면 미측정(null)입니다.
import_spotify.py를 다시 실행하면 data/source를 덮어쓰므로, 손으로 추가한 행은 다시 변환 후 재입력해야 합니다.
ID는 영구 식별자로 유지하세요. ID를 바꾸면 개인 기록 연결이 끊깁니다. 곡 ID 형식은 강제하지 않습니다.
build 후 브라우저 새로고침. 배포판은 npm.cmd run build. 검증은 `load()` 한 곳에서 모두 수행합니다.

## 특성 확장
feature_definitions.json의 features 배열에 id,label,enabled,weight,description 추가(값 범위는 항상 0~1). version을 올리고 track_features.csv에 같은 이름의 열을 추가해 값을 입력한 뒤 build.
기본 7개: energy, mood, acoustic, vocal, rhythm, tempo, loudness (tempo·loudness 가중치 0.5).
특성 ID 의미를 바꾸기보다는 새 ID를 만들고 이전 항목 enabled:false 권장. 가중치 0은 비교 제외.
검색의 '특성으로 찾기' UI는 정의에서 자동 생성. 가중 절대거리/가중 코사인 지원. 공통 차원 수가 적은 비교는 과대평가될 수 있으므로 표시된 차원 수를 확인하세요. 영벡터/공통값 없음은 코사인 점수 없음.

## 저장 구조
- data/source: 사람이 편집하는 원본 CSV/JSON (진실의 원천, git 관리)
- python/catalog.py: pandas 검증(validate), SQLite/NumPy/JSON 생성(build), SQLite 검색(search)
- data/generated/ (git 제외, build로 재생성): catalog.sqlite(분석/SQL 조회용, 브라우저는 읽지 않음), quality.json(커버리지 보고), imputation_report.md/json(결측 처리 실험)
- public/data/catalog.json: 앱이 읽는 유일한 카탈로그(schemaVersion 2, camelCase). Python 없이 실행할 수 있도록 git에 포함
- dist/ (git 제외): npm run build 결과물
- src/data/catalogRepository.mjs: 앱 카탈로그 로딩/검색/유사도 경계
- src/data/userRepository.mjs: 개인기록 저장/이전/내보내기 경계
- src/data/tasteProfile.mjs: 평가로부터 재계산하는 파생 취향. 별도 원본 저장하지 않음
- python/analyze.py: 앨범 특성 요약, 내보낸 개인 기록으로 취향 방향 계산 (pandas)
- python/impute_experiment.py: 결측 처리 근거 실험 보고서
- python/import_spotify.py: 원본 데이터셋 → data/source 변환
- tests/fixtures/demo_source, tests/fixtures/catalog.json: 이전 가상 데모 12장. 데이터가 바뀌어도 테스트 결과가 같도록 파이프라인·UI 테스트에 사용 (`python python/catalog.py build --source tests/fixtures/demo_source --public tests/fixtures`로 재생성)

SQLite는 생성 결과이므로 직접 수정하면 다음 build에서 덮어씁니다. CSV 여러 개를 앱이 직접 읽지 않고 검증된 JSON을 읽습니다. 앱 실행에 Python 서버는 필요 없습니다(로그인·서버 저장만 개인 기록 API 필요). 현재 JSON 전체 로딩/클라이언트 검색이며 대규모 서버 검색/페이지네이션 미구현입니다.

## 개인화 데이터
localStorage needle-user-db-v3에 user,preferences,context,ratings,reviews,bookmarks,recommendationFeedback,playlists,playlistItems를 구분 저장. 플레이리스트 항목에 position. 카탈로그 본문은 저장하지 않음.
온보딩 seedAlbumIds/평가와 오늘의 날씨/장소는 별도. 탐색 화면의 슬라이더는 저장하지 않는 일시 UI 상태입니다.
기록 오류 시 자동 삭제/덮어쓰기하지 않고 오류 표시. 카탈로그 제거 음악의 기록은 숨기되 내보내기에 보존.
별점 수정은 리뷰와 독립. 설정에서 JSON 내보내기. JSON 재가져오기 UI는 미구현. 로그인하면 별점·감상 리뷰는 아래 개인 기록 API에 저장됩니다(관심·나중에·플레이리스트는 아직 브라우저에만). 공유 권한은 미구현.

## 개인 기록 API (backend/, Django + DRF)
회원가입·로그인과 앨범 별점·감상 리뷰를 서버 DB에 저장합니다. 서버를 켜지 않으면 앱은 예전처럼 브라우저에만 저장합니다.
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py load_catalog   # public/data/catalog.json 의 앨범을 DB에 (여러 번 실행해도 됨)
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
.\.venv\Scripts\python.exe manage.py test           # API 테스트
```
다른 창에서 `npm.cmd run dev` 를 켜면 Vite가 `/api` 요청을 8000번 서버로 넘깁니다. 설정 화면의 '계정'에서 가입·로그인합니다.
- API 문서: http://127.0.0.1:8000/api/docs/ (코드에서 자동 생성), 관리 화면: /admin/ (`manage.py createsuperuser`)
- 주요 API: `POST /api/auth/signup|login|logout/`, `GET·PATCH /api/auth/me/`(아이디 변경), `POST /api/auth/password/`(현재 비밀번호 + 새 비밀번호 확인), `GET /api/me/ratings/`, `PUT·DELETE /api/albums/{id}/rating/`, `GET·POST /api/me/reviews/?date=YYYY-MM-DD`, `PATCH·DELETE /api/me/reviews/{id}/`
- 별점은 반 별 개수(1~10)를 정수로 저장하고, 사람+앨범 유일 제약과 범위 제약을 DB에 겁니다. 남의 기록은 404로 답합니다.
- 로그인: Django 세션 쿠키(HttpOnly) + CSRF 헤더. 비밀번호는 해시로 저장. `DJANGO_SECRET_KEY` 는 환경 변수로 넣고, 개발 모드에서만 로컬 키 파일(`backend/.dev_secret_key`, 커밋 안 함)을 만들어 씁니다. `backend/db.sqlite3` 도 커밋하지 않습니다.
- 로그인하면 서버의 별점·리뷰를 불러옵니다. 계정이 비어 있으면 이 브라우저의 별점·리뷰를 올립니다. 로그아웃·초기화하면 이 브라우저의 별점·리뷰만 비우고 서버 기록은 남습니다.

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
smoke 테스트는 데모 fixture 카탈로그로, data 테스트는 fixture와 실제 카탈로그 무결성을 함께 검사합니다. 실제 브라우저/모바일/스크린리더/외부 API는 별도 검증 필요.
앨범 아트 파일·음원은 포함하지 않습니다(커버는 Spotify 이미지 주소). 외부 플레이리스트는 CSV·JSON 파일로 가져옵니다.
