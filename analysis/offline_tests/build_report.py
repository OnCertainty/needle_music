"""results.json + 그림 → report.html → (Edge/Chrome 헤드리스) PDF.
실행: python analysis/offline_tests/build_report.py"""
import json, subprocess
from pathlib import Path

HERE = Path(__file__).parent
R = json.loads((HERE / 'results.json').read_text(encoding='utf8'))
OUT_PDF = HERE / 'NEEDLE_오프라인_검정_보고서.pdf'


def f(x, k=3):
    return f'{x:.{k}f}'


def p(x):
    if x < 0.001:
        mant, exp = f'{x:.1e}'.split('e')
        return f'{mant}×10<sup>{int(exp)}</sup>'
    return f'{x:.3f}'


def ci(v, k=3):
    return f'[{v["ci"][0]:+.{k}f}, {v["ci"][1]:+.{k}f}]'


def verdict(v):
    return '<b class="ok">기각 (유의)</b>' if v['p_holm'] < 0.05 else '<b class="no">기각 못 함</b>'


a1, g, fam, art = R['A1_sound'], R['A2_genre'], R['A2_family'], R['A2_artist']
a3, a3f, a3s = R['A3_rare'], R['A3_all_family'], R['A3_all_sound']
a4, a5, a5r = R['A4'], R['A5_centered_vs_fixed'], R['A5_centered_vs_raw']
pairs = R['A4_pairs']
by = R['A5_by_bias']; byt = R['A5_by_bias_tests']

rare_rows = ''.join(f'<tr><td>{s["style"]}</td><td>{s["family"]}</td><td>{f(s["noFam"], 1)}</td><td>{f(s["withFam"], 1)}</td></tr>'
                    for s in sorted(a3['styles'], key=lambda s: s['withFam'] - s['noFam'], reverse=True))
pair_rows = ''.join(
    f'<tr><td>{x["pos"]} vs {x["neg"]}</td><td>{x["n"]:,}</td><td>{f(x["auc_energy"])}</td><td>{f(x["auc_model"])}</td>'
    f'<td class="{"up" if x["auc_model"] > x["auc_energy"] else "down"}">{x["auc_model"] - x["auc_energy"]:+.3f}</td><td>{p(x["p"])}</td></tr>'
    for x in pairs)
bias_names = {'harsh(-0.6)': '짠 평가자 (−0.6)', 'neutral(0)': '보통 (0)', 'generous(+0.8)': '후한 평가자 (+0.8)'}
bias_rows = ''.join(f'<tr><td>{bias_names[k]}</td><td>{f(v["fixed"])}</td><td>{f(v["centered"])}</td><td>{f(v["raw"])}</td>'
                    f'<td>{byt[k]["n"]}</td><td>{p(byt[k]["p"])}</td></tr>' for k, v in by.items())

html = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>NEEDLE 추천 알고리즘 오프라인 검정 보고서</title>
<style>
@font-face {{ font-family: 'NanumMyeongjoLocal'; src: local('NanumMyeongjo'), local('나눔명조'),
  url('file:///C:/Windows/Fonts/NanumMyeongjo.ttf'), url('file:///{(Path.home() / "AppData/Local/Microsoft/Windows/Fonts/NanumMyeongjo.ttf").as_posix()}'); }}
@page {{ size: A4; margin: 20mm 18mm 20mm 18mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: 'NanumMyeongjoLocal', 'NanumMyeongjo', '나눔명조', serif; font-size: 10.2pt; line-height: 1.72; color: #1d1d1f; word-break: keep-all; }}
h1 {{ font-size: 20pt; margin: 0 0 4pt; letter-spacing: -0.3pt; }}
.sub {{ color: #555; margin: 0 0 14pt; }}
h2 {{ font-size: 13.5pt; margin: 20pt 0 6pt; padding-bottom: 3pt; border-bottom: 1.2pt solid #2a6f97; break-after: avoid; }}
h3 {{ font-size: 11pt; margin: 12pt 0 4pt; break-after: avoid; }}
p {{ margin: 4pt 0 6pt; text-align: justify; }}
table {{ border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; font-size: 9pt; break-inside: avoid; }}
th, td {{ border-bottom: 0.6pt solid #ccc; padding: 3.5pt 5pt; text-align: center; vertical-align: middle; }}
th {{ background: #eef3f7; border-bottom: 1pt solid #2a6f97; font-weight: bold; }}
td:first-child, th:first-child {{ text-align: left; }}
.box {{ border: 0.8pt solid #2a6f97; background: #f5f9fb; padding: 8pt 11pt; margin: 8pt 0 12pt; break-inside: avoid; }}
.box p {{ margin: 2pt 0; }}
figure {{ margin: 6pt 0 10pt; text-align: center; break-inside: avoid; }}
figure img {{ width: 92%; }}
figcaption {{ font-size: 8.8pt; color: #555; margin-top: 2pt; }}
.ok {{ color: #1f6b3a; }} .no {{ color: #a33b2b; }} .up {{ color: #1f6b3a; }} .down {{ color: #a33b2b; }}
ul {{ margin: 3pt 0 6pt; padding-left: 16pt; }} li {{ margin: 1.5pt 0; }}
.small {{ font-size: 8.8pt; color: #555; }}
.page-break {{ break-before: page; }}
code {{ font-family: Consolas, monospace; font-size: 8.6pt; background: #f2f2f2; padding: 0 2pt; }}
</style></head><body>

<h1>NEEDLE 추천 알고리즘 오프라인 검정 보고서</h1>
<p class="sub">검정 A1~A5 · 대상: 앨범 440장 카탈로그와 새 코사인 추천 모델 · 2026년 11월 25일</p>

<div class="box">
<p><b>요약</b></p>
<ul>
<li><b>A1 (채택):</b> 새 비슷한 앨범 방식은 옛 방식보다 소리가 더 비슷한 앨범을 고른다. 소리 일치도 {f(a1['mean_y'])} → {f(a1['mean_x'])}, Holm 보정 p = {p(a1['p_holm'])}, 효과 크기 r = {f(a1['r'], 2)}.</li>
<li><b>A2 (대가 확인):</b> 그 대신 같은 장르 비율은 {f(g['mean_y'])} → {f(g['mean_x'])}, 같은 계열 비율은 {f(fam['mean_y'])} → {f(fam['mean_x'])}로 유의하게 낮아졌다.</li>
<li><b>A3 (채택):</b> 계열 가중치(0.5)는 희귀 스타일 앨범 13장의 이웃 품질을 높인다. 같은 계열 비율 {f(a3['mean_without'])} → {f(a3['mean_with'])}, 정확 순열 검정 p = {p(a3['p'])}, 13장 중 10장 향상, 악화 0장.</li>
<li><b>A4 (기각 못 함):</b> 신남 점수가 에너지 하나보다 낫다는 근거는 충분하지 않다. 평균 AUC {f(a4['mean_y'])} → {f(a4['mean_x'])}, Holm 보정 p = {p(a4['p_holm'])}. 라벨 쌍 16개 중 8개는 더 좋고 4개는 더 나쁘다.</li>
<li><b>A5 (기각 못 함):</b> 사용자 평균 보정 방식과 고정 (별점−3)/2 방식의 차이는 유의하지 않다(p = {p(a5['p_holm'])}). 두 방식 모두 원래 별점을 그대로 쓰는 방식보다는 유의하게 낫다.</li>
</ul></div>

<h2>1. 검정 목적과 공통 방법</h2>
<p>NEEDLE은 앨범 벡터의 코사인 유사도로 음악을 추천한다. 앨범 벡터는 오디오 특성 7개를 z점수로 맞추고 특성 가중치의 제곱근을 곱한 부분과, 장르 관련 원-핫 부분(스타일 0.7, 계열 0.5, 지역 0.6, 편성 0.3)으로 이루어진다. 이 보고서는 설계 과정에서 내린 다섯 가지 결정이 데이터로 뒷받침되는지 <b>실제 사용자 없이</b> 검정한다.</p>
<ul>
<li><b>유의수준:</b> α = 0.05, 양측 검정. A3만 방향이 정해진 가설이라 단측 검정을 썼다.</li>
<li><b>다중 비교:</b> 주 가설 6개(A1, A2 장르, A2 계열, A3, A4, A5)에 Holm–Bonferroni 보정을 적용했다.</li>
<li><b>짝지은 비교:</b> 같은 앨범·사용자·라벨 쌍에서 두 방식을 비교하므로 Wilcoxon 부호순위 검정을 썼다. 값이 0~1로 제한되고 정규분포를 가정하기 어렵기 때문이다.</li>
<li><b>효과 크기:</b> r = |Z|/√N (0.1 작음, 0.3 중간, 0.5 큼). 평균 차이의 95% 신뢰구간은 부트스트랩 5,000회로 구했다.</li>
<li><b>재현:</b> 무작위 시드 20261125를 고정했다. 스크립트는 <code>analysis/offline_tests/</code>에 있다.</li>
</ul>

<h2>2. A1·A2 — 비슷한 앨범 정렬: 옛 방식 vs 새 방식</h2>
<p><b>가설.</b> A1: 새 방식이 고른 비슷한 앨범 3장은 옛 방식보다 소리 일치도가 높다. A2: 대신 같은 장르·같은 계열 비율은 달라진다.</p>
<p><b>방법.</b> 앨범 440장 각각에 대해 두 방식으로 비슷한 앨범 3장을 고르고 지표를 계산했다.</p>
<ul>
<li>옛 방식: 오디오 특성의 가중 거리에서 같은 장르면 0.08, 같은 아티스트면 0.04를 뺀다.</li>
<li>새 방식: 앨범 벡터의 코사인 유사도.</li>
<li>소리 일치도는 장르 라벨을 쓰지 않는 지표(오디오 특성만의 코사인)라 순환 논리를 피할 수 있다. 계열 지표는 계열이 있는 380장만 계산했다.</li>
</ul>
<table><tr><th>지표 (앨범당 평균)</th><th>옛 방식</th><th>새 방식</th><th>차이 [95% CI]</th><th>N</th><th>Holm p</th><th>r</th><th>판정 (H<sub>0</sub>: 차이 없음)</th></tr>
<tr><td>소리 일치도 (A1)</td><td>{f(a1['mean_y'])}</td><td>{f(a1['mean_x'])}</td><td>{a1['mean_diff']:+.3f} {ci(a1)}</td><td>{a1['n']}</td><td>{p(a1['p_holm'])}</td><td>{f(a1['r'], 2)}</td><td>{verdict(a1)}</td></tr>
<tr><td>같은 장르 비율 (A2)</td><td>{f(g['mean_y'])}</td><td>{f(g['mean_x'])}</td><td>{g['mean_diff']:+.3f} {ci(g)}</td><td>{g['n']}</td><td>{p(g['p_holm'])}</td><td>{f(g['r'], 2)}</td><td>{verdict(g)}</td></tr>
<tr><td>같은 계열 비율 (A2)</td><td>{f(fam['mean_y'])}</td><td>{f(fam['mean_x'])}</td><td>{fam['mean_diff']:+.3f} {ci(fam)}</td><td>{fam['n']}</td><td>{p(fam['p_holm'])}</td><td>{f(fam['r'], 2)}</td><td>{verdict(fam)}</td></tr>
<tr><td>같은 아티스트 비율 (참고)</td><td>{f(art['mean_y'])}</td><td>{f(art['mean_x'])}</td><td>{art['mean_diff']:+.3f} {ci(art)}</td><td>{art['n']}</td><td>{p(art['p'])}*</td><td>{f(art['r'], 2)}</td><td>—</td></tr>
</table>
<p class="small">* 보정 전 p값 (주 가설이 아닌 참고 지표).</p>
<figure><img src="fig_a12.png"><figcaption>그림 1. 비슷한 앨범 3장의 지표 평균 (앨범 440장)</figcaption></figure>
<p><b>해석.</b> 새 방식은 소리 일치도를 0.089 높였고 효과 크기도 크다(r = {f(a1['r'], 2)}). 옛 방식은 장르 보정값(0.08)이 앨범 사이 거리 차이보다 커서, 사실상 같은 장르를 먼저 고른 뒤 그 안에서 소리를 비교했다. 그래서 같은 장르 비율은 옛 방식이 높고, 비슷한 앨범 3장 중 27.7%가 같은 아티스트의 다른 앨범이었다. 새 방식은 같은 계열 비율을 82%로 유지하면서 같은 아티스트 비율을 16.4%로 낮춰, 온보딩에서 새 앨범을 더 많이 보여 준다. <b>결론:</b> 두 방식은 우열보다는 장단점의 관계다. "소리의 결이 비슷한 앨범"이라는 서비스 목적에는 새 방식이 맞다.</p>

<h2 class="page-break">3. A3 — 계열 가중치는 희귀 스타일 앨범에 도움이 되는가</h2>
<p><b>가설.</b> H<sub>1</sub>: 계열 가중치를 0.5로 두면 0일 때보다, 같은 스타일 앨범이 3장 이하인 "희귀 스타일" 앨범의 비슷한 앨범 5장 중 같은 계열 비율이 높아진다(단측).</p>
<p><b>방법.</b> 대상은 희귀 스타일 앨범 13장이다. 계열 가중치만 0과 0.5로 바꾸고 나머지 가중치는 그대로 두었다. 표본이 작아 정규 근사 대신 <b>부호 뒤집기 정확 순열 검정</b>(2<sup>13</sup> = 8,192가지 경우를 모두 계산)을 썼다. 보조로 계열이 있는 앨범 380장 전체에 대해 Wilcoxon 검정도 했다.</p>
<table><tr><th>대상</th><th>계열 0</th><th>계열 0.5</th><th>차이 [95% CI]</th><th>N</th><th>p</th><th>판정</th></tr>
<tr><td>희귀 스타일 앨범 (주 가설)</td><td>{f(a3['mean_without'])}</td><td>{f(a3['mean_with'])}</td><td>{a3['mean_diff']:+.3f} {ci(a3)}</td><td>{a3['n']}</td><td>{p(a3['p_holm'])} (Holm)</td><td>{verdict(a3)}</td></tr>
<tr><td>계열이 있는 앨범 전체: 같은 계열 비율</td><td>{f(a3f['mean_y'])}</td><td>{f(a3f['mean_x'])}</td><td>{a3f['mean_diff']:+.3f} {ci(a3f)}</td><td>{a3f['n']}</td><td>{p(a3f['p'])}</td><td>참고</td></tr>
<tr><td>계열이 있는 앨범 전체: 소리 일치도</td><td>{f(a3s['mean_y'])}</td><td>{f(a3s['mean_x'])}</td><td>{a3s['mean_diff']:+.3f} {ci(a3s)}</td><td>{a3s['n']}</td><td>{p(a3s['p'])}</td><td>참고 (대가)</td></tr>
</table>
<figure><img src="fig_a3.png"><figcaption>그림 2. 희귀 스타일 앨범 13장의 같은 계열 비율 (회색: 계열 가중치 0, 파랑: 0.5)</figcaption></figure>
<p><b>해석.</b> 희귀 스타일 앨범 13장 중 10장이 좋아졌고 나빠진 앨범은 없다. 이 앨범들은 같은 스타일의 짝이 거의 없어서 스타일 가중치의 덕을 보지 못한다. 계열이 그 빈자리를 채운다. 카탈로그 전체로 보면 같은 계열 비율이 0.104 오르는 대신 소리 일치도는 0.011 내려간다. 대가가 작으므로 계열 가중치 0.5를 유지하는 근거가 된다. 펑크(Funk)처럼 계열을 넣어도 변화가 없는 앨범도 있다.</p>
<table><tr><th>스타일</th><th>계열</th><th>계열 0</th><th>계열 0.5</th></tr>{rare_rows}</table>

<h2 class="page-break">4. A4 — '신나는' 점수는 에너지 하나보다 나은가</h2>
<p><b>가설.</b> H<sub>1</sub>: 오디오 특성 7개로 학습한 로지스틱 회귀(신남 점수)가 에너지 하나보다 "신나는 곡"과 "신나지 않는 곡"을 더 잘 구분한다.</p>
<p><b>방법.</b></p>
<ul>
<li>정답 라벨: 원본 데이터셋의 상황 라벨. 신나는 곡은 party, dance, happy, edm, 신나지 않는 곡은 sleep, sad, study, chill이다.</li>
<li>평가 방식: 신나는 라벨 1개와 신나지 않는 라벨 1개로 만든 쌍 16개 각각을 학습에서 빼고(그 쌍에 속한 곡은 다른 라벨에 있어도 제외), 그 쌍으로 평가했다. 라벨 자체를 외워서 맞히는 것을 막기 위해서다.</li>
<li>쌍마다: 같은 곡들에 대한 두 AUC를 DeLong 검정으로 비교했다.</li>
<li>전체: 쌍 16개의 AUC 차이를 Wilcoxon 부호순위 검정으로 묶었다(주 가설).</li>
</ul>
<table><tr><th>전체 (라벨 쌍 16개)</th><th>에너지 하나</th><th>신남 점수</th><th>차이 [95% CI]</th><th>Holm p</th><th>r</th><th>판정</th></tr>
<tr><td>평균 AUC</td><td>{f(a4['mean_y'])}</td><td>{f(a4['mean_x'])}</td><td>{a4['mean_diff']:+.3f} {ci(a4)}</td><td>{p(a4['p_holm'])}</td><td>{f(a4['r'], 2)}</td><td>{verdict(a4)}</td></tr></table>
<figure><img src="fig_a4.png"><figcaption>그림 3. 학습에서 뺀 라벨 쌍 16개의 AUC (파랑: 신남 점수가 더 높음, 빨강: 에너지가 더 높음)</figcaption></figure>
<table><tr><th>평가한 라벨 쌍</th><th>곡 수</th><th>에너지 AUC</th><th>신남 점수 AUC</th><th>차이</th><th>DeLong p</th></tr>{pair_rows}</table>
<p><b>해석.</b> 평균은 0.038 높지만 라벨 쌍마다 결과가 크게 갈려서 전체적으로는 유의하지 않다.</p>
<ul>
<li><b>신남 점수가 크게 앞선 경우:</b> sleep과의 구분(AUC 차이 +0.15~+0.23). 잠들기용 곡은 에너지만 보면 애매한 경우가 많은데, 어쿠스틱·음량 특성이 이를 보완했다.</li>
<li><b>에너지가 앞선 경우:</b> happy vs sad, happy vs chill(−0.09~−0.12). 회귀식이 party·dance·edm에 맞춰 학습되면서 "음량이 큰 곡 = 신나는 곡"으로 기울었고, 조용하지만 밝은 happy 곡을 놓쳤다.</li>
</ul>
<p>설계 문서에서 "신남 점수가 더 낫다(0.925 vs 0.892)"고 한 근거는 특성 9개 버전의 평균값이었고, 이번 검정으로는 확인되지 않았다. 신남 점수를 계속 쓰려면 라벨 구성을 다시 정하고, 사람이 판정한 곡으로 검증(검정 계획 C2)하는 것이 필요하다.</p>

<h2 class="page-break">5. A5 — 사용자 벡터의 별점 가중 방식</h2>
<p><b>가설.</b> H<sub>1</sub>: 별점에서 사용자 평균을 빼는 방식(기록이 적으면 평균을 3점 쪽으로 당김, k = 3)이 고정 (별점−3)/2 방식보다 NDCG@10이 높다.</p>
<p><b>방법.</b> 모의 사용자 300명을 만들었다.</p>
<ul>
<li>각 사용자는 앨범 벡터 2개를 섞은 "진짜 취향"을 갖는다.</li>
<li>취향에 맞는 앨범일수록 고를 확률이 높게 해서 12장을 고르고 별점을 매긴다. 별점에는 평가 성향(짠 −0.6 / 보통 0 / 후한 +0.8)과 잡음을 더했다.</li>
<li>나머지 앨범을 세 방식으로 정렬하고, 진짜 취향 점수로 정한 관련도(0~3단계)로 NDCG@10을 계산했다.</li>
</ul>
<table><tr><th>비교</th><th>평균 보정</th><th>비교 대상</th><th>차이 [95% CI]</th><th>N</th><th>p</th><th>r</th><th>판정</th></tr>
<tr><td>vs 고정 (별점−3)/2 (주 가설)</td><td>{f(a5['mean_x'])}</td><td>{f(a5['mean_y'])}</td><td>{a5['mean_diff']:+.3f} {ci(a5)}</td><td>{a5['n']}</td><td>{p(a5['p_holm'])} (Holm)</td><td>{f(a5['r'], 2)}</td><td>{verdict(a5)}</td></tr>
<tr><td>vs 원래 별점 그대로 (참고)</td><td>{f(a5r['mean_x'])}</td><td>{f(a5r['mean_y'])}</td><td>{a5r['mean_diff']:+.3f} {ci(a5r)}</td><td>{a5r['n']}</td><td>{p(a5r['p'])}</td><td>{f(a5r['r'], 2)}</td><td>참고</td></tr></table>
<figure><img src="fig_a5.png"><figcaption>그림 4. 평가 성향별 NDCG@10 (모의 사용자, 집단당 약 100명)</figcaption></figure>
<table><tr><th>평가 성향</th><th>고정</th><th>평균 보정</th><th>원래 별점</th><th>N</th><th>평균 보정 vs 고정 p (보정 전)</th></tr>{bias_rows}</table>
<p><b>해석.</b> 두 방식의 차이(+0.011)는 유의하지 않고 효과도 매우 작다(r = {f(a5['r'], 2)}). 평균 보정의 이점은 짠 평가자와 후한 평가자 집단에서만 방향이 보이고(+0.02 내외), 보통 집단에서는 오히려 조금 낮다. 원래 별점을 그대로 쓰면 낮은 별점도 양의 신호가 되어, 보통·후한 평가자에서 성능이 크게 떨어진다. <b>결론:</b> 사용자 평균 보정은 "평가 성향이 서로 다른 사용자에게도 안전한 선택"이라는 이론적 근거로 유지할 수 있다. 하지만 "더 정확하다"고 주장하려면 실제 사용자 데이터(검정 계획 B1)가 필요하다.</p>

<h2>6. 종합</h2>
<table><tr><th>검정</th><th>결정 사항</th><th>결과</th><th>후속 조치</th></tr>
<tr><td>A1</td><td>비슷한 앨범을 코사인 벡터로</td><td class="up">소리 일치도 유의하게 향상</td><td>유지</td></tr>
<tr><td>A2</td><td>(A1의 대가)</td><td class="down">같은 장르·계열·아티스트 비율 감소</td><td>장르를 더 원하면 비슷한 앨범에서만 스타일 가중치를 높이는 방안 검토</td></tr>
<tr><td>A3</td><td>계열 가중치 0.5</td><td class="up">희귀 스타일 앨범 개선 (악화 0)</td><td>유지</td></tr>
<tr><td>A4</td><td>'신나는' = 특성 7개 회귀</td><td class="down">에너지 하나보다 낫다는 근거 부족</td><td>라벨 구성 재검토, 사람 판정 100곡으로 검증</td></tr>
<tr><td>A5</td><td>별점의 사용자 평균 보정</td><td>고정 방식과 차이 없음, 원래 별점보다는 우수</td><td>유지하되 실제 사용자 데이터로 재검정</td></tr>
</table>

<h2>7. 한계</h2>
<ul>
<li><b>실제 사용자 없음:</b> A5는 모의 사용자 결과다. 모의 사용자는 앨범 벡터로 만든 취향이라, 이 벡터를 쓰는 모델에 유리할 수 있다.</li>
<li><b>약한 라벨:</b> A4의 정답 라벨은 Spotify 검색어에서 나온 상황 라벨이다. 사람이 판단하는 "신나는 곡"과는 다를 수 있다.</li>
<li><b>순환 지표:</b> 장르·계열 일치율(A2, A3)은 장르 가중치를 쓰면 오를 수밖에 없다. 그래서 장르와 무관한 소리 일치도를 함께 보고했다.</li>
<li><b>작은 표본:</b> A3의 주 표본은 13장이다. 정확 검정을 썼지만 일반화에는 한계가 있다.</li>
<li><b>시점:</b> 카탈로그는 2026년 11월 25일 기준이다. 데이터가 바뀌면 같은 스크립트로 다시 실행해야 한다.</li>
</ul>

<h2>부록 — 재현 방법</h2>
<p><code>node analysis/offline_tests/a123.mjs</code> → <code>python analysis/offline_tests/stats.py</code> → <code>python analysis/offline_tests/build_report.py</code></p>
<p class="small">사용한 도구: Node.js(앱의 추천 모듈 <code>src/data/recommender.mjs</code>를 그대로 사용), Python 3 · NumPy · pandas · SciPy · scikit-learn · matplotlib. PDF는 Edge 헤드리스 인쇄로 만들었다.</p>
</body></html>"""

(HERE / 'report.html').write_text(html, encoding='utf8')
browsers = [Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), Path('C:/Program Files/Google/Chrome/Application/chrome.exe')]
exe = next(b for b in browsers if b.exists())
subprocess.run([str(exe), '--headless=new', '--disable-gpu', '--no-pdf-header-footer', '--allow-file-access-from-files',
                f'--print-to-pdf={OUT_PDF}', (HERE / 'report.html').resolve().as_uri()], check=True, timeout=120)
print('PDF:', OUT_PDF)
