"""가설 검정 H1~H3 (최종 보고서 Ⅳ장). 실행: python analysis/hypothesis_tests/run_tests.py
결과: 같은 폴더의 results.json, fig_*.png. 무작위 시드 고정.

H1 사용자 프로필과 별점 정규화가 추천 품질(NDCG@10)에 영향을 주는가 — 모의 사용자, Friedman + Wilcoxon
H2 탐색 슬라이더(색다른·신나는·숨겨진)가 추천을 의도한 방향으로 의미 있게 바꾸는가 — h2_sliders.py
H3 결측치 계층 평균 대체가 전체 평균보다 정확한가 — leave-one-out 절대오차, Wilcoxon
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

sys.stdout.reconfigure(encoding='utf-8')
HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'python'))
from import_spotify import feature_frame, robust_bounds, FEATURE_COLUMNS, EXCITE_POSITIVE, EXCITE_NEGATIVE, SITUATION_NEGATIVE_POOL  # noqa: E402

for f in (Path('C:/Windows/Fonts/NanumMyeongjo.ttf'), Path.home() / 'AppData/Local/Microsoft/Windows/Fonts/NanumMyeongjo.ttf'):
    if f.exists():
        font_manager.fontManager.addfont(str(f))
plt.rcParams.update({'font.family': 'NanumMyeongjo', 'axes.unicode_minus': False, 'font.size': 10,
                     'axes.spines.top': False, 'axes.spines.right': False})
BLUE, RED, GREY = '#2a6f97', '#c8553d', '#bbbbbb'
rng = np.random.default_rng(20261130)
R = {}


def paired(x, y, alternative='two-sided'):
    """짝지은 Wilcoxon 부호순위. r = |Z|/√N(0 아닌 차이), 평균 차이 95% 부트스트랩 CI."""
    x, y = np.asarray(x, float), np.asarray(y, float); d = x - y; nz = d[d != 0]
    res = stats.wilcoxon(nz, alternative=alternative, method='approx') if len(nz) else None
    boot = [rng.choice(d, len(d)).mean() for _ in range(4000)]
    return {'n': int(len(d)), 'mean_x': float(x.mean()), 'mean_y': float(y.mean()), 'mean_diff': float(d.mean()),
            'ci': [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
            'p': float(res.pvalue) if res is not None else 1.0,
            'r': float(abs(res.zstatistic) / np.sqrt(len(nz))) if res is not None else 0.0}


def holm(keys):
    ps = np.array([R_flat[k]['p'] for k in keys]); order = np.argsort(ps); run = 0
    for i, j in enumerate(order):
        run = max(run, min(1.0, (len(ps) - i) * ps[j])); R_flat[keys[j]]['p_holm'] = float(run)


# ---------------------------------------------------------------- 카탈로그와 앨범 벡터 (recommender.mjs 와 같은 식)
cat = json.loads((ROOT / 'public/data/catalog.json').read_text(encoding='utf8'))
defs = [d for d in cat['featureDefinitions'] if d['enabled'] and d['weight'] > 0]
F = [d['id'] for d in defs]; W = np.array([d['weight'] for d in defs])
A = cat['albums']; n = len(A)
X = np.array([[a['features'][f] for f in F] for a in A], float)
Z = (X - X.mean(0)) / X.std(0) * np.sqrt(W)
fam = np.array([a.get('genreFamily') or '' for a in A], dtype=object)
style = np.array([a['primaryGenre'] if a.get('genreFamily') else '' for a in A], dtype=object)
region = np.array([a.get('region') or '' for a in A], dtype=object)
inst = np.array([a.get('instrumentation') or '' for a in A], dtype=object)
pop = np.array([a['popularity'] if a['popularity'] is not None else np.nan for a in A], float)
pop_pct = pd.Series(pop).rank(pct=True).fillna(0.5).to_numpy()
artist = np.array([a['artistIds'][0] for a in A])


def onehot(v, w):
    keys = sorted({x for x in v if x}); return w * np.array([[x == k for k in keys] for x in v], float)


def album_vectors(alpha=0.7 * (1 - 0.35)):  # 기본 '색다른' 35
    return np.hstack([Z, onehot(style, alpha), onehot(fam, .5), onehot(region, .6), onehot(inst, .3)])


V = album_vectors(); Vn = V / np.linalg.norm(V, axis=1, keepdims=True)


def profile_scores(items, weights):
    u = (weights[:, None] * Vn[items]).sum(0); nu = np.linalg.norm(u)
    return Vn @ (u / nu) if nu > 0 else np.zeros(n)


def ndcg(order, rel, k=10):
    g = rel[order[:k]]; disc = 1 / np.log2(np.arange(2, k + 2))
    ideal = np.sort(rel)[::-1][:k]; return float((g * disc).sum() / (ideal * disc).sum()) if ideal.sum() else 0.0


# ---------------------------------------------------------------- 모의 사용자 (추천 모델과 다른 생성 모델: 이상점 + 계열 선호)
fams = sorted({f for f in fam if f})
def make_user():
    p = X[rng.integers(n)] + rng.normal(0, 0.08, X.shape[1])          # 좋아하는 소리(이상점)
    a = rng.dirichlet(np.ones(X.shape[1])) * X.shape[1]                # 특성별 중요도
    liked = set(rng.choice(fams, 2, replace=False))                    # 좋아하는 계열 2개
    sound = -np.sqrt(((X - p) ** 2 * a).sum(1)); fpref = np.array([1.0 if f in liked else 0.0 for f in fam])
    zs = lambda v: (v - v.mean()) / (v.std() or 1)
    util = 0.6 * zs(sound) + 0.4 * zs(fpref) + 0.35 * rng.normal(size=n)
    bias = rng.normal(0, 0.8)                                          # 짠/후한 평가 성향
    expo = np.exp(1.3 * zs(util)) * (0.3 + pop_pct)                     # 좋아하고 유명할수록 들어 봄
    items = rng.choice(n, 15, replace=False, p=expo / expo.sum())
    r = np.clip(np.round((3 + bias + 1.0 * zs(util)[items] + 0.5 * rng.normal(size=15)) * 2) / 2, 0.5, 5)
    cand = np.setdiff1d(np.arange(n), items)
    q = np.quantile(util[cand], [0.70, 0.85, 0.95]); rel = np.zeros(n); rel[cand] = np.digitize(util[cand], q)
    return dict(items=items, r=r, util=util, rel=rel, cand=cand, bias=bias)

users = [make_user() for _ in range(500)]

def weights(scheme, r):
    if scheme == 'raw':
        return r.copy()
    if scheme == 'fixed':
        return np.clip((r - 3) / 2, -1, 1)
    m = (r.sum() + 3 * 3) / (len(r) + 3)                                # 현재 방식: 사용자 평균(3점 쪽 축소)
    return np.clip((r - m) / 2, -1, 1)

conds = {'popularity': None, 'raw': 'raw', 'fixed': 'fixed', 'centered': 'centered'}
ND = {k: [] for k in conds}
for u in users:
    for k, sch in conds.items():
        s = pop_pct.copy() if sch is None else profile_scores(u['items'], weights(sch, u['r']))
        order = u['cand'][np.argsort(-s[u['cand']], kind='stable')]
        ND[k].append(ndcg(order, u['rel']))
ND = {k: np.array(v) for k, v in ND.items()}
bias = np.array([u['bias'] for u in users])
fr = stats.friedmanchisquare(*ND.values())
R_flat = {
    'H1_profile_vs_popularity': paired(ND['centered'], ND['popularity']),
    'H1_centered_vs_raw': paired(ND['centered'], ND['raw']),
    'H1_centered_vs_fixed': paired(ND['centered'], ND['fixed']),
}
gain = ND['centered'] - ND['fixed']
rho = stats.spearmanr(np.abs(bias), gain)
R['H1'] = {'friedman': {'chi2': float(fr.statistic), 'p': float(fr.pvalue), 'k': 4, 'n': len(users)},
           'means': {k: float(v.mean()) for k, v in ND.items()},
           'bias_vs_gain_spearman': {'rho': float(rho.statistic), 'p': float(rho.pvalue)},
           'by_bias': {name: {k: float(v[m].mean()) for k, v in ND.items()} | {'n': int(m.sum())}
                       for name, m in (('짠 평가자 (bias < -0.5)', bias < -0.5), ('보통', np.abs(bias) <= 0.5), ('후한 평가자 (bias > 0.5)', bias > 0.5))}}

# ---------------------------------------------------------------- H3 결측치 대체: 실측값을 하나씩 가리고(leave-one-out) 맞히기
src = ROOT / 'data/source'
tracks = pd.read_csv(src / 'tracks.csv', dtype=str).set_index('track_id')
albums_df = pd.read_csv(src / 'albums.csv', dtype=str, keep_default_na=False).set_index('album_id')
ta = pd.read_csv(src / 'track_artists.csv', dtype=str); first = ta[ta.position == '1'].set_index('track_id').artist_id
tf = pd.read_csv(src / 'track_features.csv').set_index('track_id')
meas = tf[tf.source.isin(['dataset', 'reccobeats'])].drop(columns='source')
fr_ = meas.join(tracks[['album_id']]).assign(artist=first.reindex(meas.index), genre=lambda d: albums_df.primary_genre.reindex(d.album_id).to_numpy())
H3 = {}; errs = {}
for f in FEATURE_COLUMNS:
    v = fr_[f]; ok = v.notna(); d = fr_[ok]
    def loo(key):
        s = d.groupby(key)[f].transform('sum'); c = d.groupby(key)[f].transform('count')
        return ((s - d[f]) / (c - 1)).where(c > 1)
    glob = (d[f].sum() - d[f]) / (len(d) - 1)
    hier = loo('album_id').fillna(loo('artist')).fillna(loo('genre')).fillna(glob)
    e_h, e_g = (hier - d[f]).abs(), (glob - d[f]).abs()
    R_flat[f'H3_{f}'] = paired(e_g, e_h, alternative='greater')  # 전체 평균 오차가 계층 대체 오차보다 큰가
    rs = stats.spearmanr(hier, d[f])
    H3[f] = {'mae_global': float(e_g.mean()), 'mae_hier': float(e_h.mean()), 'improve': float(1 - e_h.mean() / e_g.mean()),
             'spearman': float(rs.statistic), 'sd_true': float(d[f].std()), 'sd_imputed': float(hier.std()), 'n': int(len(d))}
    errs[f] = (e_g.to_numpy(), e_h.to_numpy())
R['H3'] = H3
R['H3_coverage'] = {'tracks': int(len(tf)), 'imputed': int(tf.source.str.startswith('imputed').sum())}

# ---------------------------------------------------------------- 다중 비교 보정 (가설별 묶음)
holm(['H1_profile_vs_popularity', 'H1_centered_vs_raw', 'H1_centered_vs_fixed'])
holm([k for k in R_flat if k.startswith('H3_')])
R['tests'] = R_flat

# ---------------------------------------------------------------- 그림
def save(fig, name):
    fig.tight_layout(); fig.savefig(HERE / name, dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.4, 2.6))
lab = {'popularity': '인기도만\n(프로필 없음)', 'raw': '프로필 +\n원래 별점', 'fixed': '프로필 +\n(별점-3)/2', 'centered': '프로필 +\n사용자 평균 보정'}
ks = list(lab); means = [ND[k].mean() for k in ks]
ci = [np.percentile([rng.choice(ND[k], len(ND[k])).mean() for _ in range(2000)], [2.5, 97.5]) for k in ks]
ax.bar(range(4), means, color=[GREY, GREY, GREY, BLUE], yerr=np.array([[m - c[0] for m, c in zip(means, ci)], [c[1] - m for m, c in zip(means, ci)]]), capsize=3)
for i, m_ in enumerate(means):
    ax.text(i, m_ + 0.03, f'{m_:.3f}', ha='center', fontsize=8)
ax.set_xticks(range(4), [lab[k] for k in ks], fontsize=8.5); ax.set_ylabel('NDCG@10 (모의 사용자 500명)'); ax.set_ylim(0, max(means) * 1.25)
save(fig, 'fig_h1.png')


fig, ax = plt.subplots(figsize=(6.4, 2.5))
x_ = np.arange(len(FEATURE_COLUMNS)); kor = {'energy': '에너지', 'mood': '밝기', 'acoustic': '어쿠스틱', 'vocal': '보컬', 'rhythm': '리듬감', 'tempo': '템포', 'loudness': '음량'}
ax.bar(x_ - .18, [H3[f]['mae_global'] for f in FEATURE_COLUMNS], .36, color=GREY, label='전체 평균 대체')
ax.bar(x_ + .18, [H3[f]['mae_hier'] for f in FEATURE_COLUMNS], .36, color=BLUE, label='계층 평균 대체 (앨범→아티스트→장르)')
ax.set_xticks(x_, [kor[f] for f in FEATURE_COLUMNS]); ax.set_ylabel('평균 절대오차 (0~1 척도)'); ax.legend(frameon=False, fontsize=8)
save(fig, 'fig_h3.png')

(HERE / 'results.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=float), encoding='utf8')
P = lambda k: f"{R_flat[k]['mean_x']:.3f} vs {R_flat[k]['mean_y']:.3f} diff {R_flat[k]['mean_diff']:+.3f} p={R_flat[k]['p']:.2e} holm={R_flat[k].get('p_holm', float('nan')):.2e} r={R_flat[k]['r']:.2f}"
print('H1 friedman', R['H1']['friedman']); [print(' ', k, P(k)) for k in R_flat if k.startswith('H1')]
print(' bias vs gain', R['H1']['bias_vs_gain_spearman']); print(' by bias', json.dumps(R['H1']['by_bias'], ensure_ascii=False))
for f in FEATURE_COLUMNS:
    h = H3[f]; print('H3', f, f"mae {h['mae_global']:.3f}->{h['mae_hier']:.3f} improve {h['improve']:.0%} rho {h['spearman']:.2f} sd {h['sd_true']:.3f}->{h['sd_imputed']:.3f}", P(f'H3_{f}'))

# ---------------------------------------------------------------- H1 확장: 별점 몇 개부터 프로필이 인기도보다 나은가 (콜드 스타트 기준 5개 점검)
cs = {}
for k in (1, 2, 3, 4, 5):
    nd_prof, nd_pop, nd_blend = [], [], []
    for u in users:
        items, r = u['items'][:k], u['r'][:k]; c = np.setdiff1d(np.arange(n), items)
        rel = np.zeros(n); q = np.quantile(u['util'][c], [0.70, 0.85, 0.95]); rel[c] = np.digitize(u['util'][c], q)
        prof = profile_scores(items, weights('centered', r)); w = min(1, k / 5)
        for s, out in ((prof, nd_prof), (pop_pct, nd_pop), (w * prof + (1 - w) * (2 * pop_pct - 1), nd_blend)):
            out.append(ndcg(c[np.argsort(-s[c], kind='stable')], rel))
    cs[k] = {'profile': float(np.mean(nd_prof)), 'popularity': float(np.mean(nd_pop)), 'blend_current': float(np.mean(nd_blend)),
             'profile_vs_blend': paired(nd_prof, nd_blend), 'profile_vs_popularity': paired(nd_prof, nd_pop)}
R['cold_start'] = cs
(HERE / 'results.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=float), encoding='utf8')
for k, v in cs.items():
    print('COLD', k, f"profile {v['profile']:.3f} blend {v['blend_current']:.3f} pop {v['popularity']:.3f} | prof-blend {v['profile_vs_blend']['mean_diff']:+.3f} p={v['profile_vs_blend']['p']:.1e} | prof-pop p={v['profile_vs_popularity']['p']:.1e}")

fig, ax = plt.subplots(figsize=(6.4, 2.6)); ks_ = list(cs)
ax.plot(ks_, [cs[k]['profile'] for k in ks_], marker='o', color=BLUE, label='프로필만 (수정 후)')
ax.plot(ks_, [cs[k]['blend_current'] for k in ks_], marker='o', color=RED, label='인기도 혼합 (수정 전, 별점 5개까지)')
ax.plot(ks_, [cs[k]['popularity'] for k in ks_], marker='o', color=GREY, label='인기도만')
ax.set_xticks(ks_); ax.set_xlabel('남긴 별점 수'); ax.set_ylabel('NDCG@10'); ax.legend(frameon=False, fontsize=8); ax.set_ylim(0, .6)
save(fig, 'fig_h1_cold.png')
