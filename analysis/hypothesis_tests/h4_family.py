"""H4: 계열 가중치 β(현재 0.5)가 있으면 추천이 유의하게 좋아지는가 — 절제 실험(β = 0 과 비교).
실행: python analysis/hypothesis_tests/h4_family.py  → h4_results.json, fig_h4.png

① 추천 정확도: 모의 사용자 NDCG@10, β ∈ {0, 0.25, 0.5, 0.75, 1.0} (Friedman + Wilcoxon β=0.5 vs 0)
   - 집단 A: 취향 = 소리 + 좋아하는 계열 (기본 생성 모델)
   - 집단 B: 취향 = 소리만 (계열 선호 없음) → 계열 가중치가 해가 되지 않는지 확인
② 비슷한 앨범: 같은 스타일 앨범이 3장 이하인 '희귀 스타일' 앨범의 이웃 5장 중 같은 계열 비율 (부호 뒤집기 정확 순열 검정)
   (표본이 20개를 넘으면 무작위 10만 번 몬테카를로 순열 검정)
③ 대가: 비슷한 앨범의 소리 일치도 (오디오 특성만의 코사인)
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
BLUE, GREY, RED = '#2a6f97', '#bbbbbb', '#c8553d'
rng = np.random.default_rng(20261130)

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
onehot = lambda v, w: w * np.array([[x == k for k in sorted({y for y in v if y})] for x in v], float)
ALPHA = 0.7 * (1 - 0.35)  # 기본 '색다른' 35
def vectors(beta, alpha=ALPHA):
    V = np.hstack([Z, onehot(style, alpha), onehot(fam, beta), onehot(region, .6), onehot(inst, .3)]); return V / np.linalg.norm(V, axis=1, keepdims=True)
BETAS = (0.0, 0.25, 0.5, 0.75, 1.0)
VEC = {b: vectors(b) for b in BETAS}

def ndcg(order, rel, k=10):
    disc = 1 / np.log2(np.arange(2, k + 2)); ideal = np.sort(rel)[::-1][:k]
    return float((rel[order[:k]] * disc).sum() / (ideal * disc).sum()) if ideal.sum() else 0.0

fams = sorted({f for f in fam if f})
def make_users(seed, family_weight, count=500):
    g = np.random.default_rng(seed); zs = lambda v: (v - v.mean()) / (v.std() or 1); out = []
    for _ in range(count):
        p = X[g.integers(n)] + g.normal(0, 0.08, X.shape[1]); a = g.dirichlet(np.ones(X.shape[1])) * X.shape[1]
        liked = set(g.choice(fams, 2, replace=False)); fpref = np.array([1.0 if f in liked else 0.0 for f in fam])
        util = (1 - family_weight) * zs(-np.sqrt(((X - p) ** 2 * a).sum(1))) + family_weight * zs(fpref) + 0.35 * g.normal(size=n)
        expo = np.exp(1.3 * zs(util)) * (0.3 + pop_pct); items = g.choice(n, 15, replace=False, p=expo / expo.sum())
        r = np.clip(np.round((3 + g.normal(0, 0.8) + zs(util)[items] + 0.5 * g.normal(size=15)) * 2) / 2, 0.5, 5)
        m = (r.sum() + 9) / 18; w = np.clip((r - m) / 2, -1, 1)
        cand = np.setdiff1d(np.arange(n), items); q = np.quantile(util[cand], [.70, .85, .95]); rel = np.zeros(n); rel[cand] = np.digitize(util[cand], q)
        out.append(dict(items=items, w=w, rel=rel, cand=cand))
    return out

def paired(x, y, alternative='two-sided'):
    x, y = np.asarray(x, float), np.asarray(y, float); d = x - y; nz = d[d != 0]
    res = stats.wilcoxon(nz, alternative=alternative, method='approx') if len(nz) else None
    boot = [rng.choice(d, len(d)).mean() for _ in range(4000)]
    return {'n': int(len(d)), 'mean_x': float(x.mean()), 'mean_y': float(y.mean()), 'mean_diff': float(d.mean()),
            'ci': [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))], 'p': float(res.pvalue) if res else 1.0,
            'r': float(abs(res.zstatistic) / np.sqrt(len(nz))) if res else 0.0}

OUT = {}
# ① 추천 정확도
for key, fw, seed in (('A_sound_and_family', 0.4, 404), ('B_sound_only', 0.0, 505)):
    users = make_users(seed, fw); nd = {b: [] for b in BETAS}
    for u in users:
        for b in BETAS:
            Vn = VEC[b]; prof = (u['w'][:, None] * Vn[u['items']]).sum(0); s = Vn @ (prof / np.linalg.norm(prof))
            nd[b].append(ndcg(u['cand'][np.argsort(-s[u['cand']], kind='stable')], u['rel']))
    fr = stats.friedmanchisquare(*nd.values())
    OUT[key] = {'means': {b: float(np.mean(v)) for b, v in nd.items()}, 'friedman': {'chi2': float(fr.statistic), 'p': float(fr.pvalue)},
                'beta05_vs_0': paired(nd[0.5], nd[0.0])}

# ② 희귀 스타일 앨범의 비슷한 앨범 (현재 β 0.5 vs 0)
counts = pd.Series(style[style != '']).value_counts(); rare = np.array([s != '' and counts[s] <= 3 for s in style])
def neighbours(Vn, i, k=5):
    s = Vn @ Vn[i]; s[i] = -9; return np.argsort(-s)[:k]
fam_with, fam_without, snd_with, snd_without = [], [], [], []
for i in range(n):
    if not fam[i]:
        continue
    nw, n0 = neighbours(VEC[0.5], i), neighbours(VEC[0.0], i)
    fam_with.append(np.mean(fam[nw] == fam[i])); fam_without.append(np.mean(fam[n0] == fam[i]))
    snd_with.append(float((Zn[nw] @ Zn[i]).mean())); snd_without.append(float((Zn[n0] @ Zn[i]).mean()))
fam_with, fam_without = np.array(fam_with), np.array(fam_without)
has_fam = np.array([bool(f) for f in fam]); rare_mask = rare[has_fam]
d = fam_with[rare_mask] - fam_without[rare_mask]
# 표본이 20개 이하면 2^n 가지를 모두 계산(정확 검정), 넘으면 무작위 10만 번(몬테카를로 순열 검정)
exact = len(d) <= 20
perm = stats.permutation_test((d,), np.mean, permutation_type='samples', n_resamples=np.inf if exact else 100_000, alternative='greater', random_state=7)
OUT['rare_similar'] = {'n_rare': int(rare_mask.sum()), 'with': float(fam_with[rare_mask].mean()), 'without': float(fam_without[rare_mask].mean()),
                       'p_exact': float(perm.pvalue), 'method': 'exact' if exact else 'monte carlo 100000', 'improved': int((d > 0).sum()), 'worse': int((d < 0).sum())}
OUT['all_similar_family'] = paired(fam_with, fam_without)
OUT['all_similar_sound'] = paired(snd_with, snd_without)

# Holm: 주 가설 2개 (A 정확도, B 정확도). 희귀 스타일·소리 일치도는 보조 분석으로만 남김(보고서에서 제외)
keys = [('A_sound_and_family', OUT['A_sound_and_family']['beta05_vs_0']), ('B_sound_only', OUT['B_sound_only']['beta05_vs_0'])]
ps = np.array([k[1]['p'] for k in keys]); order = np.argsort(ps); run = 0
for i, j in enumerate(order):
    run = max(run, min(1.0, (len(ps) - i) * ps[j])); keys[j][1]['p_holm'] = float(run)
(HERE / 'h4_results.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float), encoding='utf8')

for key in ('A_sound_and_family', 'B_sound_only'):
    v = OUT[key]; t = v['beta05_vs_0']
    print(key, 'NDCG by beta', {b: round(m, 4) for b, m in v['means'].items()}, f"friedman p={v['friedman']['p']:.1e}",
          f"| 0.5 vs 0: {t['mean_x']:.4f} vs {t['mean_y']:.4f} diff {t['mean_diff']:+.4f} [{t['ci'][0]:+.4f},{t['ci'][1]:+.4f}] p={t['p']:.1e} holm={t['p_holm']:.1e} r={t['r']:.2f}")
print('rare', OUT['rare_similar']); print('all family', {k: round(v, 4) if isinstance(v, float) else v for k, v in OUT['all_similar_family'].items()})
print('all sound', {k: round(v, 4) if isinstance(v, float) else v for k, v in OUT['all_similar_sound'].items()})

fig, ax = plt.subplots(figsize=(4.6, 2.8))
for key, lab, c in (('A_sound_and_family', '취향 = 소리 + 계열 (집단 A)', BLUE), ('B_sound_only', '취향 = 소리만 (집단 B)', GREY)):
    ys = [OUT[key]['means'][b] for b in BETAS]
    ax.plot(BETAS, ys, marker='o', ms=3.5, color=c, label=lab)
    for b, y in zip(BETAS, ys):
        ax.annotate(f'{y:.3f}', (b, y), textcoords='offset points', xytext=(-13, 5) if c == BLUE else (12, -12), ha='center', fontsize=7, color=c if c == BLUE else '#888')
ax.axvline(0.5, color=RED, lw=.8, ls='--'); ax.text(0.51, ax.get_ylim()[0] + 0.005, '현재 β = 0.5', color=RED, fontsize=7.5)
ax.set_xticks(BETAS); ax.set_xlabel('계열 가중치 β'); ax.set_ylabel('NDCG@10 (모의 사용자 500명)'); ax.legend(frameon=False, fontsize=8, loc='upper left')
fig.tight_layout(); fig.savefig(HERE / 'fig_h4.png', dpi=200); plt.close(fig)
