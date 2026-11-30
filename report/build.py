"""NEEDLE 최종 보고서 PDF 만들기 (계획서와 같은 양식).
실행: python report/build.py  →  report/NEEDLE_최종보고서_팀33.pdf

- 표지는 계획서와 같은 배치, 본문은 나눔명조, 쪽 번호 '- n -'(표지 제외)
- 굵은 글씨는 제목·부제목만. 부제목 끝의 마침표는 지운다
- 본문 문단은 스페이스 두 칸 들여쓰기
"""
import html, io, re, subprocess, sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pypdf import PdfWriter, PdfReader

sys.stdout.reconfigure(encoding='utf-8')
HERE = Path(__file__).parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from edits import REPLACE

FIGS = ROOT / 'analysis' / 'hypothesis_tests'
IMAGES = ['fig_h1.png', 'fig_h1_cold.png', 'fig_h2_sliders.png', 'fig_h3.png', 'fig_h4.png']  # 본문의 그림 2~6 순서
FONT = Path('C:/Windows/Fonts/NanumMyeongjo.ttf')  # 나눔명조 (굵게는 브라우저가 합성)
EDGE = Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
OUT = HERE / 'NEEDLE_최종보고서_팀33.pdf'
NB2 = '\u00a0\u00a0'  # 스페이스 두 칸 들여쓰기

# ---------------------------------------------------------------- 수식 (matplotlib mathtext 로 SVG)
FORMULAS = [
    r'$z_{a,f} = \sqrt{w_f}\,\frac{x_{a,f} - \mu_f}{\sigma_f}$',
    r'$\mathrm{sim}(a,b) = \frac{\mathbf{v}_a \cdot \mathbf{v}_b}{\Vert \mathbf{v}_a \Vert \, \Vert \mathbf{v}_b \Vert}$',
    r'$\mathbf{u} = \sum_{i} s_i \, \frac{\mathbf{v}_i}{\Vert \mathbf{v}_i \Vert}, \qquad \mathrm{score}(a) = \mathrm{sim}(\mathbf{u}, \mathbf{v}_a)$',
    r'$\tilde{m} = \frac{\sum_{j=1}^{n} r_j + 3k}{n + k}, \qquad s_i = \mathrm{clip}\left(\frac{r_i - \tilde{m}}{2},\, -1,\, 1\right)$',
    r'$\mathrm{base}(a) = \omega\,\mathrm{score}(a) + (1-\omega)\,(2p_a - 1), \qquad \omega = \min\left(1, \frac{n_{\mathrm{ratings}}}{5}\right)$',
    r'$a^{*} = \mathrm{arg\,max}_{a \in C \setminus S} \left[ \lambda\,\mathrm{score}(a) - (1-\lambda) \max_{b \in S}\, \mathrm{sim}(a,b) \right]$',
    r'$P(y=1 \,|\, \mathbf{x}) = \frac{1}{1 + e^{-(\beta_0 + \beta^{T}\mathbf{x})}}, \qquad \min_{\beta}\; -\sum_i \log P(y_i \,|\, \mathbf{x}_i) + \frac{\lambda_{2}}{2}\Vert \beta \Vert^{2}$',
    r'$\mathrm{NDCG@10} = \frac{\sum_{i=1}^{10} \mathrm{rel}_i \,/\, \log_2(i+1)}{\mathrm{IDCG@10}}, \qquad \mathrm{MAE} = \frac{1}{N}\sum_{j} | \hat{x}_j - x_j |$',
]
plt.rcParams.update({'mathtext.fontset': 'cm'})
def formula_svg(tex):
    fig = plt.figure(figsize=(0.01, 0.01)); fig.text(0, 0, tex, fontsize=17)
    buf = io.StringIO(); fig.savefig(buf, format='svg', bbox_inches='tight', pad_inches=0.04, transparent=True); plt.close(fig)
    svg = buf.getvalue(); return svg[svg.index('<svg'):]

# ---------------------------------------------------------------- 그림 1 (문서의 구성도를 같은 배치로 다시 그림)
def figure1():
    W, H, ax, bx, cx, ra, rb = 214, 88, 130, 380, 630, 110, 270
    def box(x, y, name, lines, main=False):
        fill = '#e8f0fa' if main else 'none'; stroke = '#2a6f97' if main else '#555'; sw = 2 if main else 1.2
        t = [f'<rect x="{x-W/2}" y="{y-H/2}" width="{W}" height="{H}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>',
             f'<text x="{x}" y="{y-20}" text-anchor="middle" font-size="13" font-weight="bold">{name}</text>']
        for i, l in enumerate(lines):
            t.append(f'<text x="{x}" y="{y-4+16*i}" text-anchor="middle" font-size="11.5" fill="#333">{html.escape(l)}</text>')
        return ''.join(t)
    arrow = '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#555"/></marker></defs>'
    lines = (f'<g fill="none" stroke="#555" stroke-width="1.2">'
             f'<path d="M{ax+W/2} {ra}H{bx-W/2}" marker-end="url(#ar)"/><path d="M{bx+W/2} {ra}H{cx-W/2}" marker-end="url(#ar)"/>'
             f'<path d="M{cx} {ra+H/2}V{rb-H/2}" marker-end="url(#ar)"/>'
             f'<path d="M{cx-W/2} {rb}H{bx+W/2}" marker-start="url(#ar)" marker-end="url(#ar)"/>'
             f'<path d="M{bx-W/2} {rb}H{ax+W/2}" marker-start="url(#ar)" marker-end="url(#ar)"/></g>')
    labels = (f'<text x="{cx+10}" y="{(ra+rb)/2+4}" font-size="11.5" fill="#444">catalog.json 읽기</text>'
              f'<text x="{(cx-W/2+bx+W/2)/2}" y="{rb-H/2-10}" text-anchor="middle" font-size="11.5" fill="#444">읽기·쓰기</text>'
              f'<text x="{(bx-W/2+ax+W/2)/2}" y="{rb-H/2-10}" text-anchor="middle" font-size="11.5" fill="#444">로그인 시 동기화</text>')
    boxes = (box(ax, ra, '외부 데이터', ['Spotify Tracks Dataset', 'Spotify Web API', 'ReccoBeats API'])
             + box(bx, ra, 'Python 데이터 파이프라인', ['수집 · 정제 · 앨범 선정', '장르·계열, 결측치 대체', '신남·상황 점수 모델 학습'])
             + box(cx, ra, '카탈로그 DB', ['CSV 원본 → 검증(catalog.py)', 'SQLite · catalog.json', '앨범 988 · 곡 10,539'])
             + box(cx, rb, 'React 앱 (브라우저)', ['화면: main.jsx', '추천: recommender.mjs', '검색: catalogRepository'], main=True)
             + box(bx, rb, '개인 기록 저장소', ['userRepository · serverApi', '관심·나중에·플레이리스트', '브라우저 localStorage'])
             + box(ax, rb, '백엔드 API · 서버 DB', ['Django + DRF', '로그인 · 별점·리뷰 API', 'SQLite (계정·기록)']))
    return f'<svg viewBox="0 20 760 310" class="diagram" font-family="NanumMyeongjo">{arrow}{lines}{boxes}{labels}</svg>'

# ---------------------------------------------------------------- 인라인 서식
def inline(t, keep_bold=False):
    t = t.replace('&#32;', ' ').replace('&#91;', '[')
    t = re.sub(r'\\([\[\]~_*|#<>`-])', r'\1', t)
    t = html.escape(t, quote=False)
    t = re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
    t = re.sub(r'\*\*(.+?)\*\*', (r'<b>\1</b>' if keep_bold else r'\1'), t)
    # 나눔명조에는 위 첨자 숫자(⁻⁷⁹)가 없어 글자가 벌어지므로 <sup> 로 바꾼다
    sup = str.maketrans('⁻⁰¹²³⁴⁵⁶⁷⁸⁹', '−0123456789')
    t = re.sub('[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+', lambda m: f'<sup>{m.group(0).translate(sup)}</sup>', t)
    return t.replace('**', '').strip()

SUB = re.compile(r'^\*\*(.+?)\*\*\s*(.*)$')
def subtitle_split(raw):
    """'**가설.** 본문' → ('가설', '본문'). 굵은 머리말이 마침표로 끝나야 부제목으로 본다."""
    m = SUB.match(raw.strip())
    if not m:
        return None
    head = m.group(1).strip()
    if not head.endswith('.'):
        return None
    return head[:-1].strip(), m.group(2)

def plain_len(c):
    return len(re.sub('<[^>]+>', '', inline(c)))

# ---------------------------------------------------------------- 마크다운 → HTML
def convert(md):
    lines = md.split('\n'); out = []; i = 0; img_i = 0; tex_i = 0; chapter = 0
    def para(text):
        text = text.strip()
        if not text:
            return
        if re.match(r'^(그림|코드)\s*\d+\.', text):
            out.append(f'<p class="cap">{inline(text)}</p>'); return
        sub = subtitle_split(text)
        if sub:
            out.append(f'<p class="sub">{inline(sub[0])}</p>')
            if sub[1].strip():
                out.append(f'<p class="body">{NB2}{inline(sub[1])}</p>')
            return
        out.append(f'<p class="body">{NB2}{inline(text)}</p>')
    while i < len(lines):
        ln = lines[i]; s = ln.strip()
        if not s:
            i += 1; continue
        if s.startswith('```'):
            lang = s[3:].strip(); buf = []; i += 1
            while not lines[i].strip().startswith('```'):
                buf.append(lines[i]); i += 1
            i += 1
            if lang == 'latex':
                out.append(f'<div class="eq">{formula_svg(FORMULAS[tex_i])}</div>'); tex_i += 1
            else:
                out.append(f'<pre class="{lang}">{html.escape(chr(10).join(buf))}</pre>')
            continue
        if s.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                cells = [c.strip() for c in re.split(r'(?<!\\)\|', lines[i].strip())[1:-1]]
                if not all(re.fullmatch(r':?-{3,}:?', c) for c in cells):
                    rows.append(cells)
                i += 1
            head, body = rows[0], rows[1:]
            left = [any(plain_len(r[j]) > 30 for r in body if j < len(r)) for j in range(len(head))]
            out.append('<table><thead><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in head) + '</tr></thead><tbody>'
                       + ''.join('<tr>' + ''.join(f'<td{" class=\"l\"" if left[j] else ""}>{inline(c)}</td>' for j, c in enumerate(r)) + '</tr>' for r in body)
                       + '</tbody></table>')
            continue
        m = re.match(r'^(#{1,3})\s+(.*)$', s) or re.match(r'^\d+\.\s+(###)\s+(.*)$', s)
        if m:
            level, text = len(m.group(1)), inline(m.group(2))
            if level == 2:
                chapter += 1
                out.append(f'<h2 class="{"first" if chapter == 1 else ""}">{text}</h2>')
            elif level == 3:
                if re.match(r'^\d+\.', text) is None:
                    text = '1. ' + text  # '1. ### 사용 기술' 처럼 번호가 목록으로 빠진 제목
                out.append(f'<h3>{text}</h3>')
            i += 1; continue
        if s.startswith('&#91;image:'):
            narrow = ' style="width:62%"' if IMAGES[img_i] == 'fig_h4.png' else ''
            out.append(f'<div class="fig"><img{narrow} src="{(FIGS / IMAGES[img_i]).as_uri()}"></div>'); img_i += 1; i += 1; continue
        if s.startswith('&#91;embedded content'):
            out.append(f'<div class="fig">{figure1()}</div>'); i += 1; continue
        if re.match(r'^(- |\d+\. )', s):
            ordered = bool(re.match(r'^\d+\. ', s)); items = []
            while i < len(lines) and re.match(r'^(- |\d+\. )', lines[i].strip()):
                items.append(re.sub(r'^(- |\d+\. )', '', lines[i].strip())); i += 1
            lis = []
            for n, it in enumerate(items, 1):
                mark = f'{n}.' if ordered else '-'
                sub = subtitle_split(it)
                body = (f'<b>{inline(sub[0])}</b> {inline(sub[1])}' if sub else inline(it))
                lis.append(f'<li><span class="mk">{mark}</span><span>{body}</span></li>')
            out.append('<ul class="list">' + ''.join(lis) + '</ul>')
            continue
        para(s); i += 1
    assert img_i == len(IMAGES) and tex_i == len(FORMULAS), (img_i, tex_i)
    return '\n'.join(out)

# ---------------------------------------------------------------- 본문 정리
md = (HERE / 'source.md').read_text(encoding='utf8')
for old, new in REPLACE:
    assert old in md, old
    md = md.replace(old, new)
start = md.index('## Ⅰ.'); src_at = md.index('**데이터·도구 출처**')
body_md, sources_md = md[start:src_at], md[src_at:].split('\n', 1)[1]

CSS = f"""
@font-face {{ font-family: NanumMyeongjo; src: url('{FONT.as_uri()}'); }}
@page {{ size: A4; margin: 30mm 25mm 25mm 25mm; }}
body {{ font-family: NanumMyeongjo, serif; font-size: 10.5pt; line-height: 1.75; color: #000; margin: 0; word-break: keep-all; }}
h2 {{ font-size: 15pt; font-weight: bold; margin: 0 0 22pt; page-break-before: always; letter-spacing: -0.3pt; }}
h2.first {{ page-break-before: avoid; }}
h3 {{ font-size: 12pt; font-weight: bold; margin: 22pt 0 10pt 4pt; page-break-after: avoid; }}
p {{ margin: 0 0 4pt; text-align: justify; }}
p.sub {{ font-weight: bold; margin: 12pt 0 3pt; page-break-after: avoid; }}
p.cap {{ text-align: center; margin: 4pt 0 14pt; font-size: 9.5pt; }}
code {{ font-family: Consolas, NanumMyeongjo; font-size: 9pt; }}
sup {{ font-size: 0.72em; line-height: 0; }}
pre {{ font-family: Consolas, 'NanumGothic', monospace; font-size: 8pt; line-height: 1.45; border: 0.6pt solid #888; padding: 7pt 9pt; margin: 8pt 0 4pt; white-space: pre-wrap; page-break-inside: avoid; }}
table {{ border-collapse: collapse; width: 100%; margin: 8pt 0 12pt; font-size: 9.2pt; line-height: 1.5; page-break-inside: auto; }}
tr {{ page-break-inside: avoid; }}
th, td {{ border: 0.8pt solid #000; padding: 4pt 5pt; text-align: center; vertical-align: middle; font-weight: normal; }}
td.l {{ text-align: left; }}
.fig {{ text-align: center; margin: 10pt 0 2pt; page-break-inside: avoid; }}
.fig img {{ max-width: 100%; max-height: 95mm; }}
.diagram {{ width: 100%; }}
.eq {{ text-align: center; margin: 6pt 0 10pt; }}
.eq svg {{ height: auto; max-width: 100%; }}
ul.list {{ list-style: none; padding: 0; margin: 4pt 0 8pt; }}
ul.list li {{ display: flex; gap: 5pt; text-align: justify; margin-bottom: 2pt; }}
ul.list .mk {{ flex: none; min-width: 10pt; }}
.refs h2 {{ text-align: center; }}
.refs p {{ margin-bottom: 10pt; }}
"""
body_html = convert(body_md)
src_items = [inline(re.sub(r'^- ', '', l.strip())) for l in sources_md.strip().split('\n') if l.strip().startswith('- ')]
refs_html = '<div class="refs"><h2>〈데이터·도구 출처〉</h2>' + ''.join(f'<p>[{n}] {t}</p>' for n, t in enumerate(src_items, 1)) + '</div>'
(HERE / 'body.html').write_text(f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><style>{CSS}'
                                '@page { @bottom-center { content: "- " counter(page) " -"; font-family: NanumMyeongjo; font-size: 10pt; } }'
                                f'</style></head><body>{body_html}{refs_html}</body></html>', encoding='utf8')

COVER = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><style>{CSS}
@page {{ margin: 0; }}
.cover {{ height: 297mm; display: flex; flex-direction: column; align-items: center; text-align: center; }}
.t {{ font-size: 24pt; line-height: 1.6; margin-top: 62mm; letter-spacing: 1pt; }}
.c {{ font-size: 17pt; line-height: 1.75; margin-top: 66mm; }}
.c .track {{ margin-top: 6pt; }}
.m {{ font-size: 13pt; line-height: 1.65; margin-top: 30mm; }}
.d {{ font-size: 13pt; margin-top: 12pt; }}
</style></head><body><div class="cover">
<div class="t">사용자 취향 데이터 기반<br>음악 큐레이션 웹앱 NEEDLE 최종 보고서</div>
<div class="c">26-2 소프트웨어융합개론 팀프로젝트 과제<br>지도교수 이대호<div class="track">데이터사이언스 트랙</div></div>
<div class="m">팀 33<br>글로벌문화기술융합전공 2022103413 박준호<br>글로벌문화기술융합전공 2022103417 배은솔<br>글로벌문화기술융합전공 2023103347 김보경</div>
<div class="d">2026. 11. 30.</div>
</div></body></html>"""
(HERE / 'cover.html').write_text(COVER, encoding='utf8')

def print_pdf(src, dst):
    subprocess.run([str(EDGE), '--headless', '--disable-gpu', '--no-pdf-header-footer', '--allow-file-access-from-files',
                    f'--print-to-pdf={dst}', src.as_uri()], check=True, capture_output=True, timeout=180)

print_pdf(HERE / 'cover.html', HERE / '_cover.pdf'); print_pdf(HERE / 'body.html', HERE / '_body.pdf')
w = PdfWriter()
for f in ('_cover.pdf', '_body.pdf'):
    for p in PdfReader(HERE / f).pages:
        w.add_page(p)
with open(OUT, 'wb') as fh:
    w.write(fh)
print('pages', len(PdfReader(OUT).pages), '→', OUT)
