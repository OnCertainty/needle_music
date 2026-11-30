"""H2: 탐색 슬라이더 '색다른' · '신나는' · '숨겨진'의 가중치가 추천에 의미 있는 효과를 주는가.
실행: python analysis/hypothesis_tests/h2_sliders.py  → h2_results.json, fig_h2_*.png

절차 (과적합을 막기 위해 사용자 집단을 셋으로 나눔)
 1) 검증 집단(500명)으로 현재 가중치를 검증한다.
 2) 기준을 못 넘은 슬라이더만 조정 집단(500명)에서 가중치 후보를 비교해 고른다.
 3) 처음 보는 재검증 집단(500명)으로 고른 가중치를 다시 검증한다.

'의미 있는 효과'의 기준 (결과를 보기 전에 정함)
 C1 방향: 슬라이더 양 끝(0 vs 100)에서 목표 지표가 의도한 방향으로 유의하게 다르다 (Wilcoxon, Holm p < 0.05).
 C2 체감: 기본값에서 끝(100)으로 옮겼을 때 상위 10개 중 평균 3개 이상이 바뀐다.
 C3 취향 비용: 그때 NDCG@10 하락이 0.05 이하다.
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
BLUE, RED, GREY = '#2a6f97', '#c8553d', '#bbbbbb'
C2_CHANGED, C3_COST = 3.0, 0.05

# ---------------------------------------------------------------- 카탈로그 (recommender.mjs 와 같은 앨범 벡터)
cat = json.loads((ROOT / 'public/data/catalog.json').read_text(encoding='utf8'))
defs = [d for d in cat['featureDefinitions'] if d['enabled'] and d['weight'] > 0]
F = [d['id'] for d in defs]; W = np.array([d['weight'] for d in defs])
A = cat['albums']; n = len(A)
X = np.array([[a['features'][f] for f in F] for a in A], float)
Z = (X - X.mean(0)) / X.std(0) * np.sqrt(W); Zn = Z / np.linalg.norm(Z, axis=1, keepdims=True)
fam = np.array([a.get('genreFamily') or '' for a in A], dtype=object)
style = np.array([a['primaryGenre'] if a.get('genreFamily') else '' for a in A], dtype=object)
region = np.array([a.get('region') or '' for a in A], dtype=object); inst = np.array([a.get('instrumentation') or '' for a in A], dtype=object)
pop = pd.Series([a['popularity'] for a in A], dtype=float); pop_pct = pop.rank(pct=True).fillna(0.5).to_numpy()
excite = np.array([a['excitement'] if a['excitement'] is not None else .5 for a in A])
artist = np.array([a['artistIds'][0] for a in A])
artist_code = pd.factorize(artist)[0]
onehot = lambda v, w: w * np.array([[x == k for k in sorted({y for y in v if y})] for x in v], float)
OH = {k: onehot(v, 1.0) for k, v in (('style', style), ('fam', fam), ('region', region), ('inst', inst))}  # 한 번만 만든다
def vectors(alpha, beta=.5):
    V = np.hstack([Z, alpha * OH['style'], beta * OH['fam'], .6 * OH['region'], .3 * OH['inst']]); return V / np.linalg.norm(V, axis=1, keepdims=True)
RED_V = vectors(.7); RED_SIM = RED_V @ RED_V.T           # MMR 중복 판정: 고정 가중치
_cache = {}
def vecs(alpha, beta):
    k = (round(alpha, 4), round(beta, 4))
    if k not in _cache:  # setdefault 는 매번 vectors() 를 계산해 캐시가 무의미했다
        _cache[k] = vectors(alpha, beta)
    return _cache[k]

# 현재 앱 (recommender.mjs) 의 슬라이더 매핑
CURRENT = dict(alpha0=.7, alpha1=0.0, beta0=.5, beta1=.5, lam0=.85, lam1=.75, gE=.1, gH=.15)
def params_at(P, d):
    t = d / 100; return P['alpha0'] + (P['alpha1'] - P['alpha0']) * t, P['beta0'] + (P['beta1'] - P['beta0']) * t, P['lam0'] + (P['lam1'] - P['lam0']) * t
centered = lambda v: (v - 50) / 50

def recommend(u, P, distance=35, energy=50, popular=50, k=10):
    alpha, beta, lam = params_at(P, distance); Vn = vecs(alpha, beta)
    w = u['w']; prof = (w[:, None] * Vn[u['items']]).sum(0); prof /= np.linalg.norm(prof)
    s = Vn @ prof + P['gE'] * centered(energy) * (2 * excite - 1) + P['gH'] * centered(popular) * (1 - 2 * pop_pct)
    # MMR (recommender.mjs 의 mmr 와 같은 규칙, numpy 로 벡터화): λ·점수 − (1−λ)·이미 고른 앨범과의 최대 유사도,
    # 같은 아티스트는 한 바퀴에 한 번 (남은 후보가 모두 쓰인 아티스트면 바퀴를 새로 시작)
    c = u['cand']; pool = c[np.argsort(-s[c], kind='stable')][:120]; ps = s[pool]; pa = artist_code[pool]
    taken = np.zeros(len(pool), bool); used = np.zeros(artist_code.max() + 1, bool); maxsim = np.zeros(len(pool)); first = True; out = []
    while len(out) < k:
        free = ~taken & ~used[pa]
        if not free.any():
            used[:] = False; free = ~taken
        val = lam * ps - (0 if first else (1 - lam) * maxsim); val[~free] = -np.inf
        b = int(np.argmax(val)); out.append(pool[b]); taken[b] = True; used[pa[b]] = True
        sim = RED_SIM[pool, pool[b]]; maxsim = sim if first else np.maximum(maxsim, sim); first = False
    return np.array(out)

def ndcg(order, rel, k=10):
    disc = 1 / np.log2(np.arange(2, k + 2)); ideal = np.sort(rel)[::-1][:k]
    return float((rel[order[:k]] * disc).sum() / (ideal * disc).sum()) if ideal.sum() else 0.0

# ---------------------------------------------------------------- 모의 사용자 (run_tests.py 와 같은 생성 모델)
fams = sorted({f for f in fam if f})
def make_users(seed, count=500):
    rng = np.random.default_rng(seed); out = []
    zs = lambda v: (v - v.mean()) / (v.std() or 1)
    for _ in range(count):
        p = X[rng.integers(n)] + rng.normal(0, 0.08, X.shape[1]); a = rng.dirichlet(np.ones(X.shape[1])) * X.shape[1]
        liked = set(rng.choice(fams, 2, replace=False)); fpref = np.array([1.0 if f in liked else 0.0 for f in fam])
        util = 0.6 * zs(-np.sqrt(((X - p) ** 2 * a).sum(1))) + 0.4 * zs(fpref) + 0.35 * rng.normal(size=n)
        expo = np.exp(1.3 * zs(util)) * (0.3 + pop_pct); items = rng.choice(n, 15, replace=False, p=expo / expo.sum())
        r = np.clip(np.round((3 + rng.normal(0, 0.8) + zs(util)[items] + 0.5 * rng.normal(size=15)) * 2) / 2, 0.5, 5)
        m = (r.sum() + 9) / (15 + 3); w = np.clip((r - m) / 2, -1, 1)
        cand = np.setdiff1d(np.arange(n), items); q = np.quantile(util[cand], [.70, .85, .95]); rel = np.zeros(n); rel[cand] = np.digitize(util[cand], q)
        out.append(dict(items=items, w=w, rel=rel, cand=cand, liked_styles={style[i] for i, x in zip(items, r) if x >= m and style[i]},
                        liked_fams={fam[i] for i, x in zip(items, r) if x >= m and fam[i]}))
    return out

# ---------------------------------------------------------------- 지표
SLIDERS = {
    '색다른': dict(arg='distance', default=35, metric='new_style', label='처음 보는 장르 비율', direction=+1),
    '신나는': dict(arg='energy', default=50, metric='excite', label='평균 신남 점수', direction=+1),
    '숨겨진': dict(arg='popular', default=50, metric='popularity', label='평균 인기도 백분위', direction=-1),
}
POS = (0, 25, 50, 75, 100)
def metrics(u, L):
    pair = [Zn[a] @ Zn[b] for i, a in enumerate(L) for b in L[i + 1:]]
    return dict(new_style=float(np.mean([style[a] != '' and style[a] not in u['liked_styles'] for a in L])),
                new_family=float(np.mean([fam[a] != '' and fam[a] not in u['liked_fams'] for a in L])),
                ils=float(np.mean(pair)), excite=float(excite[L].mean()), popularity=float(pop_pct[L].mean()), ndcg=ndcg(L, u['rel']))

def evaluate(users, P, sliders=SLIDERS):
    res = {}
    for name, S in sliders.items():
        rows = {p: [] for p in POS}; changed = []; cost = []
        for u in users:
            base = recommend(u, P)
            per = {}
            for pos in POS:
                L = recommend(u, P, **{S['arg']: pos}); per[pos] = L; rows[pos].append(metrics(u, L))
            changed.append(len(set(per[100]) - set(base))); cost.append(metrics(u, base)['ndcg'] - rows[100][-1]['ndcg'])
        df = {pos: pd.DataFrame(v) for pos, v in rows.items()}
        m = S['metric']; lo, hi = df[0][m].to_numpy(), df[100][m].to_numpy()
        d = hi - lo; nz = d[d != 0]; w = stats.wilcoxon(nz, method='approx') if len(nz) else None
        fr = stats.friedmanchisquare(*[df[p][m] for p in POS])
        res[name] = {'metric': m, 'means': {p: float(df[p][m].mean()) for p in POS},
                     'new_family': {p: float(df[p]['new_family'].mean()) for p in POS}, 'ils': {p: float(df[p]['ils'].mean()) for p in POS},
                     'ndcg': {p: float(df[p]['ndcg'].mean()) for p in POS},
                     'end_diff': float(d.mean()), 'p': float(w.pvalue) if w else 1.0, 'r': float(abs(w.zstatistic) / np.sqrt(len(nz))) if w else 0.0,
                     'friedman_chi2': float(fr.statistic), 'friedman_p': float(fr.pvalue),
                     'changed_at_100': float(np.mean(changed)), 'ndcg_cost_at_100': float(np.mean(cost)),
                     'cost_p': float(stats.wilcoxon(np.array(cost)[np.array(cost) != 0], method='approx').pvalue) if np.any(np.array(cost) != 0) else 1.0}
    ps = [res[k]['p'] for k in res]; order = np.argsort(ps); run = 0
    for i, j in enumerate(order):
        run = max(run, min(1.0, (len(ps) - i) * ps[j])); res[list(res)[j]]['p_holm'] = float(run)
    for name, v in res.items():
        S = sliders[name]; right_way = np.sign(v['end_diff']) == S['direction']
        v['C1'] = bool(right_way and v['p_holm'] < .05); v['C2'] = v['changed_at_100'] >= C2_CHANGED; v['C3'] = v['ndcg_cost_at_100'] <= C3_COST
        v['pass'] = v['C1'] and v['C2'] and v['C3']
    return res

def show(tag, res):
    for k, v in res.items():
        print(f"{tag} {k}: {v['metric']} 0→100 {v['means'][0]:.3f}→{v['means'][100]:.3f} holm p={v['p_holm']:.1e} r={v['r']:.2f} | "
              f"changed@100 {v['changed_at_100']:.2f} | ndcg cost {v['ndcg_cost_at_100']:+.4f} | C1 {v['C1']} C2 {v['C2']} C3 {v['C3']} → {'PASS' if v['pass'] else 'FAIL'}")

OUT = {'criteria': {'C2_changed': C2_CHANGED, 'C3_cost': C3_COST}, 'current': CURRENT}
validation = make_users(101); before = evaluate(validation, CURRENT); OUT['before'] = before; show('BEFORE', before)

# ---------------------------------------------------------------- 개선: 기준을 못 넘은 슬라이더만, 조정 집단에서 후보 비교
tuning = make_users(202); chosen = dict(CURRENT); OUT['tuning'] = {}
CANDIDATES = {
    '색다른': [dict(lam1=l, beta1=b) for l in (.75, .70, .65, .60, .55) for b in (.5, .25, 0.0)],
    '신나는': [dict(gE=g) for g in (.1, .15, .2, .25, .3, .4)],
    '숨겨진': [dict(gH=g) for g in (.05, .075, .1, .125, .15, .2, .25, .3, .4)],  # 처음엔 위쪽만 찾아 아래 값을 추가
}
for name in SLIDERS:
    if before[name]['pass']:
        continue
    rows = []
    for cand in CANDIDATES[name]:
        P = {**chosen, **cand}; v = evaluate(tuning, P, {name: SLIDERS[name]})[name]
        rows.append({**cand, 'changed': v['changed_at_100'], 'cost': v['ndcg_cost_at_100'], 'shift': v['end_diff'], 'pass': v['pass']})
        print('TUNE', name, cand, f"changed {v['changed_at_100']:.2f} cost {v['ndcg_cost_at_100']:+.4f} shift {v['end_diff']:+.3f}", 'PASS' if v['pass'] else '')
    OUT['tuning'][name] = rows
    ok = [r for r in rows if r['pass']]
    if ok:  # 기준을 넘는 후보 중 기존 값에서 가장 적게 바꾼(취향 비용이 가장 작은) 것
        best = min(ok, key=lambda r: r['cost']); chosen.update({k: best[k] for k in CANDIDATES[name][0]})
OUT['chosen'] = chosen; print('CHOSEN', chosen)

# ---------------------------------------------------------------- 재검증: 처음 보는 사용자 집단
retest = make_users(303); after = evaluate(retest, chosen); OUT['after'] = after; show('AFTER', after)
(HERE / 'h2_results.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float), encoding='utf8')

# ---------------------------------------------------------------- 그림: 슬라이더 위치별 목표 지표와 NDCG (수정 전 / 후)
fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.6))
for ax, name in zip(axes, SLIDERS):
    b, a = before[name], after[name]
    ax.plot(POS, [b['means'][p] for p in POS], marker='o', ms=3, color=GREY, label='수정 전')
    ax.plot(POS, [a['means'][p] for p in POS], marker='o', ms=3, color=BLUE, label='수정 후')
    ax.set_title(f"'{name}' → {SLIDERS[name]['label']}", fontsize=8.5); ax.set_xticks(POS); ax.set_xlabel('슬라이더 위치', fontsize=8)
axes[0].legend(frameon=False, fontsize=8)
fig.tight_layout(); fig.savefig(HERE / 'fig_h2_sliders.png', dpi=200); plt.close(fig)
fig, ax = plt.subplots(figsize=(6.4, 2.4)); xs = np.arange(3); names = list(SLIDERS)
ax.bar(xs - .18, [before[k]['changed_at_100'] for k in names], .36, color=GREY, label='수정 전')
ax.bar(xs + .18, [after[k]['changed_at_100'] for k in names], .36, color=BLUE, label='수정 후')
ax.axhline(C2_CHANGED, color=RED, lw=1, ls='--'); ax.text(2.45, C2_CHANGED + .1, '기준 3개', color=RED, fontsize=8, ha='right')
ax.set_xticks(xs, [f"'{k}' 끝(100)" for k in names]); ax.set_ylabel('기본값 대비 바뀐 앨범 수 (10개 중)'); ax.legend(frameon=False, fontsize=8)
fig.tight_layout(); fig.savefig(HERE / 'fig_h2_changed.png', dpi=200); plt.close(fig)
