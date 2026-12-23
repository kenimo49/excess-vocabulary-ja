# Correction (2026-12-23)

## 1. The human baseline is 2020–2023, not 2020–2022

`scripts/scripts/collect_human_corpus.py` describes a 2020–2022 collection, but its Qiita query and Zenn filter use `created <= 2023-12-31`. In `data/human_corpus/metadata.json`:

| Published | Articles |
|---|---|
| 2020-01 to 2022-11 | 228 |
| 2022-12 (the month after ChatGPT's release, 2022-11-30) | 164 |
| 2023 | 308 |

472 of the 700 "pre-LLM" articles (67%) were published after ChatGPT's release. The 228 earlier articles cover 8 of the 10 themes (no `python-exception` or `web-security`).

## 2. Token-level excess-word statistics

The 651-word list counts tokens, so repetition inside one document is treated as independent evidence. A document-occurrence re-analysis in the follow-up study ([llm-text-fingerprints-ja](https://github.com/kenimo49/llm-text-fingerprints-ja), DOI [10.5281/zenodo.21413035](https://doi.org/10.5281/zenodo.21413035)) keeps 424 of the 651 words.

## 3. Coevolution (paper Section 4.5)

The original "34 of the top 50 AI excess words (68%) increased" used token counts, the uncorrected list, the contaminated baseline, and no comparison group. Re-count (`scripts/correction/coevolution_doc.py`, output `results/correction/coevolution_doc.json`):

- Document occurrence; before = the 228 articles published before 2022-12-01, after = the 277 articles from 2024-04 to 2026-03; 8 shared themes, Cochran–Mantel–Haenszel test stratified by theme, BH-FDR
- AI-excess words = AI 350 docs vs the 228 earlier articles, document χ² + BH-FDR q < 0.05, AI side → 187 words

| | Increased | Significant increase (q < 0.05) |
|---|---|---|
| 187 AI-excess words | 81.3% | 19 |
| Top 50 by ratio (≥ 10 AI docs) | 86.0% | 2 (実践, 進化) |
| Comparison: words with no AI–human difference (q > 0.5), matched on the earlier rate, 1,000 draws | 65.7% [58.8, 72.2] (187-word match) / 69.6% [58.0, 82.0] (50-word match) | — |

AI-excess words increased about 15 points more often than comparable words, but few increases are individually significant. This is a weak signal of drift, not strong evidence of coevolution. Median article length is about 5,200 characters in both periods.

## 4. Model label

The model labelled "GPT-OSS 20B (Swallow)" in the paper was run as `gpt-oss:20b` via Ollama (`data/ai_samples/metadata.json`, `scripts/generate_samples.py`). It is not a Swallow model; explanations that attribute its behaviour to Japanese-specific training do not hold.

## 5. Sensitivity of the other results (`scripts/correction/sensitivity.py`)

Using only the 228 earlier articles as the human side widens the AI–human differences:

| | All 696 human docs | Before 2022-12-01 (225) |
|---|---|---|
| Lexical AUC (follow-up study, H1) | 0.998 | 1.000 |
| Rhythm AUC | 0.897 | 0.923 |
| 「ではなく」 per 1,000 chars, AI / human | 1.56× | 1.97× |

The contamination pulls the human side toward AI text, so the published differences are conservative; their direction does not change.

The 2024–2026 human corpus (`data/human_corpus_post_llm/`) is not included in this repository.
