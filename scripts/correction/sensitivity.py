"""感度分析 (2026-12-23 の訂正): 人の側を ChatGPT 公開前 (created_at < 2022-12-01) の記事に絞って、公開済みの数字を出し直す。

1. llm-text-fingerprints-ja H1 (語彙 / リズム の AUC)。run_h1.py の run_condition をそのまま使い、repeat だけ 20 → 5
   - all        : 元と同じ (人 696)
   - strict     : 人を 2022-12-01 より前に絞る
   - strict_8th : さらに AI もテーマを人と同じ8つにそろえる (テーマの偏りで当たっていないかの確認)
2. 「ではなく」の1000字あたりの倍率 (1000字あたり) を、人を絞って出し直す
"""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

H = Path.home()
FP = H / 'repos' / 'llm-text-fingerprints-ja'
EV = H / 'repos' / 'excess-vocabulary-ja'
OUT = EV / 'results' / 'correction'
CUTOFF = '2022-12-01'

spec = importlib.util.spec_from_file_location('h1', FP / 'scripts' / 'discrimination' / 'run_h1.py')
h1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h1)
h1.N_REPEATS = 5

meta = {m['file'][len('data/human_corpus/'):-3]: m for m in json.load(open(EV / 'data' / 'human_corpus' / 'metadata.json', encoding='utf-8'))}


def created(doc_id):
    # doc_id = human/qiita/<theme>/<id>
    return meta[doc_id[len('human/'):]]['created_at']


docs = pd.read_csv(FP / 'results' / 'discrimination' / 'dataset' / 'docs.csv')
X = sparse.load_npz(FP / 'results' / 'discrimination' / 'dataset' / 'lexical_binary.npz').tocsr()
is_h = docs.group == 'human'
strict_h = is_h & docs.doc_id.map(lambda d: created(d) < CUTOFF if d.startswith('human/') else False)
human_themes = set(docs[strict_h].theme)
masks = {
    'all': np.ones(len(docs), dtype=bool),
    'strict': (~is_h | strict_h).to_numpy(),
    'strict_8th': ((~is_h & docs.theme.isin(human_themes)) | strict_h).to_numpy(),
}
rows = []
for name, m in masks.items():
    sub = docs[m].reset_index(drop=True)
    print(f'=== {name}: {len(sub)} docs (AI {int(sub.y.sum())}, 人 {int((sub.y == 0).sum())}) ===', flush=True)
    rows += h1.run_condition(name, sub, X[m], False)
fold = pd.DataFrame(rows)
fold.to_csv(OUT / 'sensitivity_h1_folds.csv', index=False)
summ = fold.groupby(['condition', 'features']).auc.agg(['mean', 'std', 'count']).round(4)
print(summ)
summ.to_csv(OUT / 'sensitivity_h1_summary.csv')

# 「ではなく」の倍率
r = pd.read_csv(FP / 'results' / 'rhythm' / 'rhythm_metrics.csv')
r = r[r.included == 1].copy()
r['count'] = r.dewanaku_per_sentence * r.n_sentences
r['chars'] = r.sent_len_char_mean * r.n_sentences
rh = r[r.group == 'human']
rh_strict = rh[rh.doc_id.map(lambda d: created(d) < CUTOFF)]


def rate(g):
    return 1000 * g['count'].sum() / g['chars'].sum()


out = {'human_all': round(rate(rh), 3), 'human_strict': round(rate(rh_strict), 3), 'n_strict': len(rh_strict), 'models': {}}
for mname, g in r[r.group == 'ai'].groupby('model'):
    out['models'][mname] = {'ratio_all': round(rate(g) / rate(rh), 2), 'ratio_strict': round(rate(g) / rate(rh_strict), 2)}
out['ai_ratio_all'] = round(rate(r[r.group == 'ai']) / rate(rh), 2)
out['ai_ratio_strict'] = round(rate(r[r.group == 'ai']) / rate(rh_strict), 2)
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open(OUT / 'sensitivity_dewanaku.json', 'w'), ensure_ascii=False, indent=1)
