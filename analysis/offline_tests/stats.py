"""NEEDLE 오프라인 검정 A1~A5. 결과는 results.json, 그림은 fig_*.png"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

sys.stdout.reconfigure(encoding='utf-8')
HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'python'))
from import_spotify import feature_frame, robust_bounds, FEATURE_COLUMNS, EXCITE_POSITIVE, EXCITE_NEGATIVE  # noqa: E402

for _f in (Path('C:/Windows/Fonts/NanumMyeongjo.ttf'), Path.home() / 'AppData/Local/Microsoft/Windows/Fonts/NanumMyeongjo.ttf'):
    if _f.exists():
        font_manager.fontManager.addfont(str(_f))
plt.rcParams.update({'font.family': 'NanumMyeongjo', 'axes.unicode_minus': False, 'font.size': 10,
                     'axes.spines.top': False, 'axes.spines.right': False})
C1, C2, GRID = '#2a6f97', '#c8553d', '#dddddd'
rng = np.random.default_rng(20261125)
R = {}


def wilcox(x, y):
    """짝지은 Wilcoxon 부호순위 (양측). 효과 크기 r = Z/√N, 평균 차이의 95% 부트스트랩 CI."""
    d = np.asarray(x, float) - np.asarray(y, float)
    nz = d[d != 0]
    res = stats.wilcoxon(nz, method='approx') if len(nz) else None
    z = abs(res.zstatistic) if res is not None else 0.0
    boot = [rng.choice(d, len(d)).mean() for _ in range(5000)]
    return {'n': int(len(d)), 'nonzero': int(len(nz)), 'mean_x': float(np.mean(x)), 'mean_y': float(np.mean(y)),
            'mean_diff': float(d.mean()), 'ci': [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
            'W': float(res.statistic) if res is not None else None, 'p': float(res.pvalue) if res is not None else 1.0,
            'r': float(z / np.sqrt(len(nz))) if len(nz) else 0.0}


# ---------------- A1 / A2 : 비슷한 앨범 (옛 방식 vs 새 방식)
a = json.load(open(HERE / 'a123.json', encoding='utf8'))
rows = a['rows']
get = lambda k, side: np.array([r[side][k] for r in rows if r[side][k] is not None])
R['A1_sound'] = wilcox(get('sound', 'new'), get('sound', 'old'))
R['A2_genre'] = wilcox(get('genre', 'new'), get('genre', 'old'))
R['A2_family'] = wilcox(get('family', 'new'), get('family', 'old'))
R['A2_artist'] = wilcox(get('artist', 'new'), get('artist', 'old'))

# ---------------- A3 : 계열 가중치 (희귀 스타일 앨범)
rare = pd.DataFrame(a['rare'])
d = (rare.withFam - rare.noFam).to_numpy()
perm = stats.permutation_test((d,), np.mean, permutation_type='samples', n_resamples=np.inf, alternative='greater')
boot = [rng.choice(d, len(d)).mean() for _ in range(5000)]
R['A3_rare'] = {'n': int(len(d)), 'mean_with': float(rare.withFam.mean()), 'mean_without': float(rare.noFam.mean()),
                'mean_diff': float(d.mean()), 'ci': [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                'p': float(perm.pvalue), 'improved': int((d > 0).sum()), 'worse': int((d < 0).sum()),
                'styles': rare[['style', 'family', 'withFam', 'noFam']].to_dict('records')}
allf = pd.DataFrame(a['allFam'])
R['A3_all_family'] = wilcox(allf.withFam, allf.noFam)
R['A3_all_sound'] = wilcox(allf.sndWith, allf.sndNo)

# ---------------- A4 : 신남 점수 vs 에너지 단독 (라벨 쌍을 뺀 검증, DeLong)
def delong(y, s1, s2):
    """같은 표본에서 두 AUC 비교 (DeLong 1988, 빠른 구현)."""
    pos, neg = s1[y == 1], s1[y == 0]
    def comps(s):
        p, n = s[y == 1], s[y == 0]
        allr = stats.rankdata(np.concatenate([p, n]))
        rp, rn = stats.rankdata(p), stats.rankdata(n)
        v10 = (allr[:len(p)] - rp) / len(n)
        v01 = 1 - (allr[len(p):] - rn) / len(p)
        return v10.mean(), v10, v01
    a1, x1, y1 = comps(s1); a2, x2, y2 = comps(s2)
    s10 = np.cov(np.vstack([x1, x2])); s01 = np.cov(np.vstack([y1, y2]))
    var = (s10 / len(x1) + s01 / len(y1))
    se = np.sqrt(var[0, 0] + var[1, 1] - 2 * var[0, 1])
    z = (a1 - a2) / se
    return float(a1), float(a2), float(z), float(2 * stats.norm.sf(abs(z)))

raw = pd.read_csv(ROOT / 'data/raw/spotify_tracks/dataset.csv')
raw = raw.dropna(subset=['artists', 'album_name', 'track_name'])
raw = raw[raw.tempo > 0]
per_track = raw.drop_duplicates('track_id')
tb, lb = robust_bounds(per_track.tempo), robust_bounds(per_track.loudness)
sub = raw[raw.track_genre.isin(EXCITE_POSITIVE + EXCITE_NEGATIVE)]
lab = sub.groupby('track_id').track_genre.agg(lambda g: frozenset(x in EXCITE_POSITIVE for x in g))
lab = lab[lab.map(len) == 1].map(lambda v: int(next(iter(v))))
sub = sub[sub.track_id.isin(lab.index)].drop_duplicates(['track_id', 'track_genre'])
X = feature_frame(sub, tb, lb)[FEATURE_COLUMNS].to_numpy(float)
y = lab.loc[sub.track_id].to_numpy()
g = sub.track_genre.to_numpy()
pairs = []
for p in EXCITE_POSITIVE:
    for q in EXCITE_NEGATIVE:
        te = np.isin(g, [p, q])
        # 학습: 두 라벨에 속한 곡은 모두 제외 (같은 곡이 다른 라벨에도 있으면 누수)
        held = set(sub.track_id[te])
        tr = ~np.isin(sub.track_id.to_numpy(), list(held))
        m = LogisticRegression(C=1.0, max_iter=2000).fit(X[tr], y[tr])
        a_m, a_e, z, pv = delong(y[te], m.decision_function(X[te]), X[te, FEATURE_COLUMNS.index('energy')])
        pairs.append({'pos': p, 'neg': q, 'n': int(te.sum()), 'auc_model': a_m, 'auc_energy': a_e, 'z': z, 'p': pv})
pairs = pd.DataFrame(pairs)
R['A4_pairs'] = pairs.to_dict('records')
R['A4'] = wilcox(pairs.auc_model, pairs.auc_energy)
R['A4']['delong_significant_better'] = int(((pairs.p < 0.05) & (pairs.auc_model > pairs.auc_energy)).sum())
R['A4']['delong_significant_worse'] = int(((pairs.p < 0.05) & (pairs.auc_model < pairs.auc_energy)).sum())

# ---------------- A5 : 사용자 벡터 별점 가중 방식 (모의 사용자)
c = json.load(open(ROOT / 'public/data/catalog.json', encoding='utf8'))
defs = [x for x in c['featureDefinitions'] if x['enabled'] and x['weight'] > 0]
F = [x['id'] for x in defs]; Wt = np.array([x['weight'] for x in defs])
al = c['albums']; n = len(al)
Xa = np.array([[x['features'][f] for f in F] for x in al])
Z = (Xa - Xa.mean(0)) / Xa.std(0) * np.sqrt(Wt)
def onehot(key, w):
    vals = sorted({x[key] for x in al if x.get(key)})
    return w * np.array([[x.get(key) == v for v in vals] for x in al], float)
style = [x['primaryGenre'] if x.get('genreFamily') else None for x in al]
sv = sorted({s for s in style if s})
V = np.hstack([Z, 0.7 * np.array([[s == v for v in sv] for s in style], float), onehot('genreFamily', .5),
               onehot('region', .6), onehot('instrumentation', .3)])
V = V / np.linalg.norm(V, axis=1, keepdims=True)
def ndcg(rank_ids, rel, k=10):
    gains = rel[rank_ids[:k]]
    dcg = (gains / np.log2(np.arange(2, k + 2))).sum()
    ideal = np.sort(rel)[::-1][:k]
    return dcg / (ideal / np.log2(np.arange(2, k + 2))).sum()
schemes = {'fixed': lambda r, m: (r - 3) / 2, 'centered': lambda r, m: np.clip((r - m) / 2, -1, 1), 'raw': lambda r, m: r}
out = {k: [] for k in schemes}; bias_of = []
for u in range(300):
    t = V[rng.choice(n, 2, replace=False)].mean(0) + 0.15 * rng.standard_normal(V.shape[1]); t /= np.linalg.norm(t)
    true = V @ t
    p = np.exp(2.5 * true); p /= p.sum()
    items = rng.choice(n, 12, replace=False, p=p)
    zt = (true - true.mean()) / true.std()
    bias = rng.choice([-0.6, 0.0, 0.8]); bias_of.append(bias)
    r = np.clip(np.round((3 + bias + 0.9 * zt[items] + 0.4 * rng.standard_normal(12)) * 2) / 2, 0.5, 5)
    m = (r.sum() + 9) / (len(r) + 3)
    cand = np.setdiff1d(np.arange(n), items)
    q = np.quantile(true[cand], [0.7, 0.85, 0.95])
    rel = np.zeros(n); rel[cand] = np.digitize(true[cand], q)  # 0~3 단계 관련도
    for k, f in schemes.items():
        w = f(r, m); uvec = (w[:, None] * V[items]).sum(0)
        s = V @ uvec if np.linalg.norm(uvec) else np.zeros(n)
        out[k].append(ndcg(cand[np.argsort(-s[cand])], rel))
bias_of = np.array(bias_of)
R['A5_centered_vs_fixed'] = wilcox(out['centered'], out['fixed'])
R['A5_centered_vs_raw'] = wilcox(out['centered'], out['raw'])
R['A5_by_bias'] = {name: {k: float(np.mean(np.array(out[k])[bias_of == b])) for k in schemes}
                   for name, b in (('harsh(-0.6)', -0.6), ('neutral(0)', 0.0), ('generous(+0.8)', 0.8))}
R['A5_by_bias_tests'] = {name: wilcox(np.array(out['centered'])[bias_of == b], np.array(out['fixed'])[bias_of == b])
                         for name, b in (('harsh(-0.6)', -0.6), ('neutral(0)', 0.0), ('generous(+0.8)', 0.8))}

# ---------------- Holm 보정 (주 가설)
primary = ['A1_sound', 'A2_genre', 'A2_family', 'A3_rare', 'A4', 'A5_centered_vs_fixed']
ps = np.array([R[k]['p'] for k in primary]); order = np.argsort(ps); adj = np.empty(len(ps)); run = 0
for i, j in enumerate(order):
    run = max(run, min(1, (len(ps) - i) * ps[j])); adj[j] = run
for k, v in zip(primary, adj):
    R[k]['p_holm'] = float(v)

# ---------------- 그림
def save(fig, name):
    fig.tight_layout(); fig.savefig(HERE / name, dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.4, 2.8))
labels = ['소리 일치도', '같은 장르', '같은 계열', '같은 아티스트']
keys = ['A1_sound', 'A2_genre', 'A2_family', 'A2_artist']
xx = np.arange(len(keys))
ax.bar(xx - 0.18, [R[k]['mean_y'] for k in keys], 0.36, color=GRID, edgecolor='#999999', label='옛 방식 (거리 + 장르·아티스트 보정)')
ax.bar(xx + 0.18, [R[k]['mean_x'] for k in keys], 0.36, color=C1, label='새 방식 (코사인 벡터)')
for i, k in enumerate(keys):
    ax.text(i - 0.18, R[k]['mean_y'] + 0.02, f"{R[k]['mean_y']:.2f}", ha='center', fontsize=8)
    ax.text(i + 0.18, R[k]['mean_x'] + 0.02, f"{R[k]['mean_x']:.2f}", ha='center', fontsize=8)
ax.set_xticks(xx, labels); ax.set_ylim(0, 1.05); ax.set_ylabel('앨범당 평균 (비슷한 앨범 3장)')
ax.legend(frameon=False, fontsize=8, loc='upper right'); save(fig, 'fig_a12.png')

fig, ax = plt.subplots(figsize=(6.4, 2.8))
rs = rare.sort_values('withFam')
for i, r_ in enumerate(rs.itertuples()):
    ax.plot([r_.noFam, r_.withFam], [i, i], color='#bbbbbb', zorder=1)
ax.scatter(rs.noFam, range(len(rs)), color=GRID, edgecolor='#888888', label='계열 가중치 0', zorder=2)
ax.scatter(rs.withFam, range(len(rs)), color=C1, label='계열 가중치 0.5', zorder=3)
ax.set_yticks(range(len(rs)), [f"{s} ({f})" for s, f in zip(rs['style'], rs['family'])], fontsize=7)
ax.set_xlabel('비슷한 앨범 5장 중 같은 계열 비율'); ax.set_xlim(-0.05, 1.05)
ax.legend(frameon=False, fontsize=8, loc='lower right'); save(fig, 'fig_a3.png')

fig, ax = plt.subplots(figsize=(6.4, 2.8))
for r_ in pairs.itertuples():
    ax.plot([0, 1], [r_.auc_energy, r_.auc_model], color=C1 if r_.auc_model > r_.auc_energy else C2, alpha=.7, marker='o', ms=3)
ax.set_xticks([0, 1], ['에너지 하나', '신남 점수 (특성 7개 회귀)']); ax.set_xlim(-0.3, 1.3)
ax.set_ylabel('학습에서 뺀 라벨 쌍의 AUC'); save(fig, 'fig_a4.png')

fig, ax = plt.subplots(figsize=(6.4, 2.6))
groups = list(R['A5_by_bias'])
xx = np.arange(len(groups)); names = {'fixed': '고정 (별점-3)/2', 'centered': '사용자 평균 보정', 'raw': '원래 별점'}
cols = {'fixed': GRID, 'centered': C1, 'raw': '#e0b16b'}
for j, k in enumerate(['fixed', 'centered', 'raw']):
    vals = [R['A5_by_bias'][gname][k] for gname in groups]
    ax.bar(xx + (j - 1) * 0.26, vals, 0.26, color=cols[k], edgecolor='#999999' if k == 'fixed' else None, label=names[k])
    for i, v in enumerate(vals):
        ax.text(i + (j - 1) * 0.26, v + 0.01, f'{v:.3f}', ha='center', fontsize=7)
ax.set_xticks(xx, ['짠 평가자 (-0.6)', '보통 (0)', '후한 평가자 (+0.8)']); ax.set_ylim(0, 1)
ax.set_ylabel('NDCG@10'); ax.legend(frameon=False, fontsize=8, ncol=3, loc='upper center', bbox_to_anchor=(0.5, 1.18))
save(fig, 'fig_a5.png')

json.dump(R, open(HERE / 'results.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1, default=float)
for k in primary + ['A2_artist', 'A3_all_family', 'A3_all_sound', 'A5_centered_vs_raw']:
    v = R[k]; print(f"{k:22s} n={v['n']:3d} x={v.get('mean_x', v.get('mean_with', 0)):.3f} y={v.get('mean_y', v.get('mean_without', 0)):.3f} "
                    f"diff={v['mean_diff']:+.3f} CI=[{v['ci'][0]:+.3f},{v['ci'][1]:+.3f}] p={v['p']:.2e} holm={v.get('p_holm', float('nan')):.2e} r={v.get('r', float('nan')):.2f}")
print('A4 delong better/worse:', R['A4']['delong_significant_better'], R['A4']['delong_significant_worse'])
print('A5 by bias:', json.dumps(R['A5_by_bias'], ensure_ascii=False))
print('A5 bias tests p:', {k: round(v['p'], 4) for k, v in R['A5_by_bias_tests'].items()})
print('A3 improved/worse:', R['A3_rare']['improved'], R['A3_rare']['worse'])
