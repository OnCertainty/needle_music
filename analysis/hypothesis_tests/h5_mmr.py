"""H5: MMR 다양성 재정렬이 있을 때와 없을 때 추천이 유의하게 다른가.
실행: python analysis/hypothesis_tests/h5_mmr.py  → h5_results.json, h5_output.txt, fig_h5.png

비교 조건 (모두 기본 슬라이더: 색다른 35 → α 0.455, λ 0.78)
 S  점수순   : 점수 상위 10개를 그대로 (MMR 없음, 아티스트 제한 없음)
 C  아티스트 제한만 : λ = 1 (유사도 감점 없음) + 같은 아티스트 한 바퀴에 한 번
 M  MMR (현재 앱) : λ = 0.78 + 아티스트 제한
주 비교는 M vs S, 분해 비교는 C vs S(아티스트 제한의 몫)와 M vs C(유사도 감점의 몫).

'유의한 효과'의 기준 (결과를 보기 전에 정함)
 D1 다양성: M이 S보다 목록 안 소리 유사도(ILS)가 낮고, 서로 다른 계열 수가 많다 (Wilcoxon 부호순위, Holm p < 0.05, 둘 다).
 D2 취향 비용: M의 NDCG@10 하락(S − M)이 0.05 이하이고, 그 95% 부트스트랩 구간 상한도 0.05 이하.
보조: 같은 아티스트 중복, 처음 보는 장르 비율, 사용자 500명 전체에 추천된 서로 다른 앨범 수(카탈로그 커버리지).
λ를 1.0~0.5로 바꾼 곡선으로 다양성과 정확도의 맞교환을 함께 본다.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

sys.stdout.reconfigure(encoding='utf-8')
HERE = Path(__file__).parent; ROOT = HERE.parents[1]
for f in (Path('C:/Windows/Fonts/NanumMyeongjo.ttf'), Path.home() / 'AppData/Local/Microsoft/Windows/Fonts/NanumMyeongjo.ttf'):
    if f.exists():
        font_manager.fontManager.addfont(str(f))
plt.rcParams.update({'font.family': 'NanumMyeongjo', 'axes.unicode_minus': False, 'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False})
BLUE, RED, GREY, GREEN = '#2a6f97', '#c8553d', '#bbbbbb', '#6a994e'
COST_MAX = 0.05
rng = np.random.default_rng(20261130)

# ---------------------------------------------------------------- 카탈로그와 앨범 벡터 (recommender.mjs 와 같음)
cat = json.loads((ROOT / 'public/data/catalog.json').read_text(encoding='utf8'))
defs = [d for d in cat['featureDefinitions'] if d['enabled'] and d['weight'] > 0]
F = [d['id'] for d in defs]; W = np.array([d['weight'] for d in defs])
A = cat['albums']; n = len(A)
X = np.array([[a['features'][f] for f in F] for a in A], float)
Z = (X - X.mean(0)) / X.std(0) * np.sqrt(W); Zn = Z / np.linalg.norm(Z, axis=1, keepdims=True)
fam = np.array([a.get('genreFamily') or '' for a in A], dtype=object)
style = np.array([a['primaryGenre'] if a.get('genreFamily') else '' for a in A], dtype=object)
region = np.array([a.get('region') or '' for a in A], dtype=object); inst = np.array([a.get('instrumentation') or '' for a in A], dtype=object)
pop_pct = pd.Series([a['popularity'] for a in A], dtype=float).rank(pct=True).fillna(0.5).to_numpy()
artist_code = pd.factorize(np.array([a['artistIds'][0] for a in A]))[0]
onehot = lambda v, w: w * np.array([[x == k for k in sorted({y for y in v if y})] for x in v], float)
OH = {k: onehot(v, 1.0) for k, v in (('style', style), ('fam', fam), ('region', region), ('inst', inst))}
def vectors(alpha, beta=.5):
    V = np.hstack([Z, alpha * OH['style'], beta * OH['fam'], .6 * OH['region'], .3 * OH['inst']]); return V / np.linalg.norm(V, axis=1, keepdims=True)
DIST = 35; ALPHA = .7 * (1 - DIST / 100); LAMBDA = .85 - .2 * DIST / 100   # 기본 '색다른' 35
V = vectors(ALPHA); RED_SIM = vectors(.7) @ vectors(.7).T                    # MMR 중복 판정은 고정 가중치 (앱과 같음)

def rerank(c, s, lam, cap, k=10, pool_size=120):
    """recommender.mjs 의 mmr() 규칙. lam=1 이면 유사도 감점 없음, cap=False 면 아티스트 제한 없음."""
    pool = c[np.argsort(-s[c], kind='stable')][:pool_size]; ps = s[pool]; pa = artist_code[pool]
    taken = np.zeros(len(pool), bool); used = np.zeros(artist_code.max() + 1, bool); maxsim = np.zeros(len(pool)); first = True; out = []
    while len(out) < k:
        free = ~taken & (~used[pa] if cap else True)
        if not free.any():
            used[:] = False; free = ~taken
        val = lam * ps - (0 if first else (1 - lam) * maxsim); val[~free] = -np.inf
        b = int(np.argmax(val)); out.append(pool[b]); taken[b] = True; used[pa[b]] = True
        sim = RED_SIM[pool, pool[b]]; maxsim = sim if first else np.maximum(maxsim, sim); first = False
    return np.array(out)

def ndcg(order, rel, k=10):
    disc = 1 / np.log2(np.arange(2, k + 2)); ideal = np.sort(rel)[::-1][:k]
    return float((rel[order[:k]] * disc).sum() / (ideal * disc).sum()) if ideal.sum() else 0.0

# ---------------------------------------------------------------- 모의 사용자 (H1·H2와 같은 생성 모델, 새 집단)
fams = sorted({f for f in fam if f})
def make_users(seed, count=500):
    g = np.random.default_rng(seed); zs = lambda v: (v - v.mean()) / (v.std() or 1); out = []
    for _ in range(count):
        p = X[g.integers(n)] + g.normal(0, 0.08, X.shape[1]); a = g.dirichlet(np.ones(X.shape[1])) * X.shape[1]
        liked = set(g.choice(fams, 2, replace=False)); fpref = np.array([1.0 if f in liked else 0.0 for f in fam])
        util = 0.6 * zs(-np.sqrt(((X - p) ** 2 * a).sum(1))) + 0.4 * zs(fpref) + 0.35 * g.normal(size=n)
        expo = np.exp(1.3 * zs(util)) * (0.3 + pop_pct); items = g.choice(n, 15, replace=False, p=expo / expo.sum())
        r = np.clip(np.round((3 + g.normal(0, 0.8) + zs(util)[items] + 0.5 * g.normal(size=15)) * 2) / 2, 0.5, 5)
        m = (r.sum() + 9) / 18; w = np.clip((r - m) / 2, -1, 1)
        cand = np.setdiff1d(np.arange(n), items); q = np.quantile(util[cand], [.70, .85, .95]); rel = np.zeros(n); rel[cand] = np.digitize(util[cand], q)
        prof = (w[:, None] * V[items]).sum(0); prof /= np.linalg.norm(prof)
        out.append(dict(cand=cand, rel=rel, s=V @ prof, liked_styles={style[i] for i, x in zip(items, r) if x >= m and style[i]}))
    return out

def metrics(u, L):
    pair = [Zn[a] @ Zn[b] for i, a in enumerate(L) for b in L[i + 1:]]
    return dict(ndcg=ndcg(L, u['rel']), ils=float(np.mean(pair)), families=len({fam[a] for a in L if fam[a]}),
                artist_dup=int(len(L) - len(set(artist_code[L]))), new_style=float(np.mean([style[a] != '' and style[a] not in u['liked_styles'] for a in L])))

def paired(x, y, alternative):
    x, y = np.asarray(x, float), np.asarray(y, float); d = x - y; nz = d[d != 0]
    res = stats.wilcoxon(nz, alternative=alternative, method='approx') if len(nz) else None
    boot = [rng.choice(d, len(d)).mean() for _ in range(4000)]
    return {'mean_x': float(x.mean()), 'mean_y': float(y.mean()), 'mean_diff': float(d.mean()),
            'ci': [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))], 'p': float(res.pvalue) if res else 1.0,
            'r': float(abs(res.zstatistic) / np.sqrt(len(nz))) if res else 0.0, 'n_changed': int(len(nz))}

def holm(ps):
    ps = np.asarray(ps, float); order = np.argsort(ps); out = np.empty_like(ps); run = 0.0
    for i, j in enumerate(order):
        run = max(run, min(1.0, (len(ps) - i) * ps[j])); out[j] = run
    return out

# ---------------------------------------------------------------- 실행
users = make_users(606)
CONDS = {'S': dict(lam=1.0, cap=False, label='점수순 (MMR 없음)'), 'C': dict(lam=1.0, cap=True, label='아티스트 제한만'),
         'M': dict(lam=LAMBDA, cap=True, label=f'MMR (현재, λ={LAMBDA:.2f})')}
lists = {k: [rerank(u['cand'], u['s'], c['lam'], c['cap']) for u in users] for k, c in CONDS.items()}
M = {k: pd.DataFrame([metrics(u, L) for u, L in zip(users, lists[k])]) for k in CONDS}
changed = {k: float(np.mean([len(set(a) - set(b)) for a, b in zip(lists[k], lists['S'])])) for k in ('C', 'M')}
coverage = {k: int(len(set(np.concatenate(lists[k])))) for k in CONDS}

OUT = {'lambda': LAMBDA, 'n_users': len(users), 'criteria': {'D1': 'ILS↓ and families↑ (Holm p<.05)', 'D2_cost_max': COST_MAX},
       'means': {k: M[k].mean().round(4).to_dict() for k in CONDS}, 'changed_vs_S': changed, 'coverage': coverage}
# 주 비교 M vs S: 다양성 두 지표 (Holm), 정확도 비용
d_ils = paired(M['S']['ils'], M['M']['ils'], 'greater')            # S − M > 0 이면 MMR이 유사도를 낮춤
d_fam = paired(M['M']['families'], M['S']['families'], 'greater')
cost = paired(M['S']['ndcg'], M['M']['ndcg'], 'two-sided')
d_ils['p_holm'], d_fam['p_holm'] = holm([d_ils['p'], d_fam['p']])
extra = {key: paired(*args) for key, args in {
    'artist_dup': (M['S']['artist_dup'], M['M']['artist_dup'], 'greater'),
    'new_style': (M['M']['new_style'], M['S']['new_style'], 'greater')}.items()}
OUT['main'] = {'ils': d_ils, 'families': d_fam, 'ndcg_cost': cost, **extra}
OUT['verdict'] = {'D1': bool(d_ils['p_holm'] < .05 and d_fam['p_holm'] < .05 and d_ils['mean_diff'] > 0 and d_fam['mean_diff'] > 0),
                  'D2': bool(cost['mean_diff'] <= COST_MAX and cost['ci'][1] <= COST_MAX)}
# 분해: 아티스트 제한의 몫(C vs S), 유사도 감점의 몫(M vs C)
OUT['decompose'] = {name: {'ils': paired(M[a]['ils'], M[b]['ils'], 'greater'), 'families': paired(M[b]['families'], M[a]['families'], 'greater'),
                           'ndcg_cost': paired(M[a]['ndcg'], M[b]['ndcg'], 'two-sided')}
                    for name, (a, b) in {'cap_only_C_vs_S': ('S', 'C'), 'similarity_M_vs_C': ('C', 'M')}.items()}
# 커버리지: 사용자 부트스트랩으로 구간
def cov_boot(k):
    idx = [rng.integers(0, len(users), len(users)) for _ in range(1000)]
    return [float(np.percentile([len(set(np.concatenate([lists[k][i] for i in ix]))) for ix in idx], q)) for q in (2.5, 97.5)]
OUT['coverage_ci'] = {k: cov_boot(k) for k in ('S', 'M')}
# λ 곡선
LAMS = (1.0, .9, .85, LAMBDA, .7, .65, .6, .5)
curve = []
for lam in LAMS:
    df = pd.DataFrame([metrics(u, rerank(u['cand'], u['s'], lam, True)) for u in users]).mean()
    curve.append({'lambda': lam, 'ndcg': float(df['ndcg']), 'ils': float(df['ils']), 'families': float(df['families'])})
OUT['lambda_curve'] = curve
(HERE / 'h5_results.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float), encoding='utf8')

lines = [f'H5 MMR (users={len(users)}, λ={LAMBDA:.2f})']
for k, c in CONDS.items():
    mm = OUT['means'][k]; lines.append(f"  {c['label']:<20} NDCG {mm['ndcg']:.3f}  ILS {mm['ils']:.3f}  계열 {mm['families']:.2f}  아티스트 중복 {mm['artist_dup']:.2f}  새 장르 {mm['new_style']:.3f}  커버리지 {coverage[k]}")
lines.append(f"  바뀐 앨범 수(vs 점수순): 제한만 {changed['C']:.2f}, MMR {changed['M']:.2f}")
for key, t in OUT['main'].items():
    lines.append(f"  [M vs S] {key:<10} diff {t['mean_diff']:+.4f} CI [{t['ci'][0]:+.4f},{t['ci'][1]:+.4f}] p={t['p']:.1e}" + (f" holm={t['p_holm']:.1e}" if 'p_holm' in t else '') + f" r={t['r']:.2f}")
for name, d in OUT['decompose'].items():
    lines.append(f"  [{name}] ILS↓ {d['ils']['mean_diff']:+.4f} (p={d['ils']['p']:.1e}), 계열↑ {d['families']['mean_diff']:+.3f} (p={d['families']['p']:.1e}), NDCG 비용 {d['ndcg_cost']['mean_diff']:+.4f} (p={d['ndcg_cost']['p']:.1e})")
lines.append(f"  커버리지 95% CI: 점수순 {OUT['coverage_ci']['S']}, MMR {OUT['coverage_ci']['M']}")
lines.append('  λ 곡선: ' + ', '.join(f"{c['lambda']:.2f}→NDCG {c['ndcg']:.3f}/ILS {c['ils']:.3f}" for c in curve))
lines.append(f"  판정: D1 {'통과' if OUT['verdict']['D1'] else '실패'}, D2 {'통과' if OUT['verdict']['D2'] else '실패'}")
(HERE / 'h5_output.txt').write_text('\n'.join(lines), encoding='utf8'); print('\n'.join(lines))

# ---------------------------------------------------------------- 그림
fig, axes = plt.subplots(1, 3, figsize=(9.2, 2.8))
keys = list(CONDS); labels = ['점수순', '아티스트\n제한만', 'MMR\n(현재)']; colors = [GREY, GREEN, BLUE]
for ax, col, title in ((axes[0], 'ils', '목록 안 소리 유사도 (낮을수록 다양)'), (axes[1], 'families', '상위 10개의 서로 다른 계열 수')):
    vals = [M[k][col].mean() for k in keys]
    err = [[M[k][col].mean() - np.percentile([rng.choice(M[k][col], len(users)).mean() for _ in range(1000)], 2.5) for k in keys],
           [np.percentile([rng.choice(M[k][col], len(users)).mean() for _ in range(1000)], 97.5) - M[k][col].mean() for k in keys]]
    ax.bar(range(3), vals, color=colors, yerr=err, capsize=3); ax.set_xticks(range(3), labels, fontsize=8); ax.set_title(title, fontsize=9)
    lo, hi = min(vals), max(vals); ax.set_ylim(lo - (hi - lo) * 1.5, hi + (hi - lo) * 0.8)
    for i, v in enumerate(vals):
        ax.text(i + 0.22, v, f'{v:.3f}' if col == 'ils' else f'{v:.2f}', ha='left', va='bottom', fontsize=7)
ax = axes[2]
ax.plot([c['ils'] for c in curve], [c['ndcg'] for c in curve], marker='o', ms=3, color=BLUE)
for c in curve:
    if round(c['lambda'], 2) not in (1.0, round(LAMBDA, 2), .65, .6, .5):
        continue  # 위쪽에 몰린 점은 이름을 생략
    ax.annotate(f"λ{c['lambda']:.2f}", (c['ils'], c['ndcg']), fontsize=6.5, xytext=(3, 3), textcoords='offset points',
                color=RED if abs(c['lambda'] - LAMBDA) < 1e-9 else '#444')
ax.scatter([OUT['means']['S']['ils']], [OUT['means']['S']['ndcg']], color=GREY, zorder=3, s=18, label='점수순')
ax.invert_xaxis(); ax.set_xlabel('목록 안 소리 유사도 (← 유사, 다양 →)', fontsize=8); ax.set_ylabel('NDCG@10'); ax.set_title('λ에 따른 맞교환', fontsize=9); ax.legend(frameon=False, fontsize=7)
fig.tight_layout(); fig.savefig(HERE / 'fig_h5.png', dpi=200); plt.close(fig)
