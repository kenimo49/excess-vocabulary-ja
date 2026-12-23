"""共進化 (人の記事がAIの語に寄ったか) を、文書単位・ChatGPT 公開前の基準で数え直す。

元の分析 (excess-vocabulary-ja scripts/scripts/coevolution_analysis.py) の問題:
  1. token で数えている (1記事の繰り返しを独立な証拠にしている)
  2. 対象の50語は token 集計の旧リスト (651語) の上位
  3. 「以前」の700本のうち 472本が 2022-12-01 以降 (ChatGPT 公開 2022-11-30 の後)
  4. 比べる相手 (AIと関係ない語) がない

ここでの数え方:
  - 文書ごとの語の集合 (llm-text-fingerprints-ja build_doc_matrix.py と同じトークナイズ)
  - 以前 = 人の記事のうち created_at < 2022-12-01 (228本)、以後 = 2024-04〜2026-03 (277本)
  - AIの語 = AI 350本 vs 以前 228本 の文書出現 χ² (Yates) + BH-FDR q<0.05 で AI 側に多い語
  - 以前と以後の比較は、テーマで層別した Cochran-Mantel-Haenszel 検定 (両方にあるテーマだけ)
  - 比べる相手 = AIと人で差のない語 (q>0.5) から、以前の文書出現率が近い語を同じ数だけ選んだもの (1000回)
"""
import importlib.util
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats
from statsmodels.stats.contingency_tables import StratifiedTable
from statsmodels.stats.multitest import multipletests

HOME = Path.home()
FP = HOME / 'repos' / 'llm-text-fingerprints-ja'
EV = HOME / 'repos' / 'excess-vocabulary-ja'
POST_DIR = EV / 'data' / 'human_corpus_post_llm'  # この repo には含めていない (CORRECTION.md)
OUT = EV / 'results' / 'correction'
CUTOFF = '2022-12-01'
SEED = 20261223

spec = importlib.util.spec_from_file_location('bdm', FP / 'scripts' / 'lexical' / 'build_doc_matrix.py')
bdm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bdm)


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding='utf-8')]


ai = load_jsonl(FP / 'results' / 'lexical' / 'doc_words_ai.jsonl')
human = load_jsonl(FP / 'results' / 'lexical' / 'doc_words_human.jsonl')
meta = {m['file']: m for m in json.load(open(EV / 'data' / 'human_corpus' / 'metadata.json', encoding='utf-8'))}
pre = [d for d in human if meta[d['path']]['created_at'] < CUTOFF]
for d in pre:
    d['theme'] = meta[d['path']]['theme_slug']

# 以後の記事を同じ規則でトークナイズ
tok = bdm.MeCabTokenizer()
post_meta = json.load(open(POST_DIR / 'metadata.json', encoding='utf-8'))
post = []
for m in post_meta:
    f = POST_DIR.parent.parent / m['file']
    text = f.read_text(encoding='utf-8')
    if len(text) < bdm.MIN_DOC_CHARS:
        continue
    words = tok.extract_words(bdm.clean_text(text))
    post.append({'path': m['file'], 'theme': m['theme_slug'], 'words': sorted(set(words))})

themes = sorted({d['theme'] for d in pre} & {d['theme'] for d in post})
pre_t = [d for d in pre if d['theme'] in themes]
post_t = [d for d in post if d['theme'] in themes]
print(f'AI {len(ai)} / 以前 {len(pre)} (共通テーマ {len(pre_t)}) / 以後 {len(post)} (共通テーマ {len(post_t)}) / テーマ {len(themes)}: {themes}')


def doc_counts(docs):
    c = defaultdict(int)
    for d in docs:
        for w in set(d['words']):
            c[w] += 1
    return c


# ── 1. AIの語 (AI vs 以前) ──
ca, cp = doc_counts(ai), doc_counts(pre)
na, np_ = len(ai), len(pre)
vocab = [w for w in set(ca) | set(cp) if ca.get(w, 0) + cp.get(w, 0) >= 5]
rows = []
for w in vocab:
    a, b = ca.get(w, 0), cp.get(w, 0)
    chi2, p, _, _ = stats.chi2_contingency([[a, na - a], [b, np_ - b]], correction=True)
    r = ((a + 1) / (na + 2)) / ((b + 1) / (np_ + 2))
    rows.append((w, a, b, r, p))
q = multipletests([r[4] for r in rows], method='fdr_bh')[1]
lex = [dict(word=w, ai_docs=a, pre_docs=b, ratio=r, p=p, q=qq) for (w, a, b, r, p), qq in zip(rows, q)]
ai_words = [x for x in lex if x['q'] < 0.05 and x['ratio'] > 1]
neutral = [x for x in lex if x['q'] > 0.5]
print(f'AIの語 (q<0.05, AI 側): {len(ai_words)} / 差のない語 (q>0.5): {len(neutral)}')


# ── 2. 以前→以後 (テーマで層別) ──
def by_theme(docs):
    g = defaultdict(list)
    for d in docs:
        g[d['theme']].append(set(d['words']))
    return g


gpre, gpost = by_theme(pre_t), by_theme(post_t)


def change(word):
    tables, pre_rates, post_rates = [], [], []
    for t in themes:
        a = sum(word in s for s in gpost[t]); n1 = len(gpost[t])
        b = sum(word in s for s in gpre[t]); n0 = len(gpre[t])
        tables.append(np.array([[a + 0.5, n1 - a + 0.5], [b + 0.5, n0 - b + 0.5]]))
        post_rates.append(a / n1); pre_rates.append(b / n0)
    st = StratifiedTable(tables)
    p = st.test_null_odds(correction=True).pvalue
    # テーマを同じ重みにした出現率
    return float(np.mean(pre_rates)), float(np.mean(post_rates)), float(st.oddsratio_pooled), float(p)


def evaluate(words):
    res = []
    for x in words:
        pr, po, orr, p = change(x['word'])
        res.append(dict(**x, pre_rate=pr, post_rate=po, mh_or=orr, p_change=p))
    if res:
        qs = multipletests([r['p_change'] for r in res], method='fdr_bh')[1]
        for r, qq in zip(res, qs):
            r['q_change'] = qq
    return res


def summarize(res):
    n = len(res)
    up = sum(r['post_rate'] > r['pre_rate'] for r in res)
    down = sum(r['post_rate'] < r['pre_rate'] for r in res)
    sig_up = sum(r['post_rate'] > r['pre_rate'] and r['q_change'] < 0.05 for r in res)
    sig_down = sum(r['post_rate'] < r['pre_rate'] and r['q_change'] < 0.05 for r in res)
    return dict(n=n, up=up, down=down, up_pct=round(100 * up / n, 1) if n else None, sig_up=sig_up, sig_down=sig_down)


# 対象: AIの語すべて と、比率の上位50語 (AI 側 10文書以上)
top50 = sorted([x for x in ai_words if x['ai_docs'] >= 10], key=lambda x: -x['ratio'])[:50]
res_all = evaluate(ai_words)
res_top = evaluate(top50)
print('AIの語すべて:', summarize(res_all))
print('上位50語:', summarize(res_top))

# ── 3. 比べる相手: 以前の出現率が近い「差のない語」 ──
rng = random.Random(SEED)
neutral_eval = {x['word']: x for x in evaluate([x for x in neutral if x['pre_docs'] >= 3])}
pool = sorted(neutral_eval.values(), key=lambda x: x['pre_rate'])
pool_rates = np.array([x['pre_rate'] for x in pool])


def matched_sample(targets):
    picked = []
    for t in targets:
        i = int(np.searchsorted(pool_rates, t['pre_rate']))
        lo, hi = max(0, i - 15), min(len(pool), i + 15)
        picked.append(pool[rng.randrange(lo, hi)])
    return picked


ups = [sum(x['post_rate'] > x['pre_rate'] for x in matched_sample(res_top)) / len(res_top) * 100 for _ in range(1000)]
ups_all = [sum(x['post_rate'] > x['pre_rate'] for x in matched_sample(res_all)) / len(res_all) * 100 for _ in range(1000)]
ctrl = dict(
    top50_up_pct_mean=round(float(np.mean(ups)), 1), top50_up_pct_p95=[round(float(np.percentile(ups, 2.5)), 1), round(float(np.percentile(ups, 97.5)), 1)],
    all_up_pct_mean=round(float(np.mean(ups_all)), 1), all_up_pct_p95=[round(float(np.percentile(ups_all, 2.5)), 1), round(float(np.percentile(ups_all, 97.5)), 1)],
    neutral_overall=summarize(list(neutral_eval.values())),
)
print('比べる相手 (差のない語、以前の出現率をそろえて1000回):', ctrl)

out = dict(
    design=dict(cutoff=CUTOFF, n_ai=len(ai), n_pre=len(pre), n_pre_common=len(pre_t), n_post=len(post), n_post_common=len(post_t), themes=themes, seed=SEED),
    n_ai_words=len(ai_words), summary_all=summarize(res_all), summary_top50=summarize(res_top), control=ctrl,
    top50=sorted(res_top, key=lambda r: -(r['post_rate'] - r['pre_rate'])),
)
json.dump(out, open(OUT / 'coevolution_doc.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
print('top50 の増減 (上位10):')
for r in out['top50'][:10]:
    print(f"  {r['word']:12s} 以前 {r['pre_rate']:.2f} → 以後 {r['post_rate']:.2f}  q={r['q_change']:.3f}")
