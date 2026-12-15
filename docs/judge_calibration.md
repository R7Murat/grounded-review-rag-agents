# Judge calibration (v1)

**No human labels were collected.** Instead, the judges were checked in two ways. First,
two judges from different model families were compared with each other: Cohen's kappa 0.72
on whether an answer is fully faithful, n = 100. Second, each judge was tested on whether it
catches 30 deliberately corrupted answers: Gemini caught 29 of 30, Qwen 30 of 30.

When two judges agree, that is not evidence that they are right. Both can miss the same
thing. The judge scores in the README have therefore not been validated against people.
Labelling a small human sample would close this gap. The set and a blind labelling app are
in the repo.

Numbers: [`eval_results/judge_calibration_v1.json`](../eval_results/judge_calibration_v1.json)
(script `eval/calibrate.py`, no API calls).

## Judges

| Role | Model | Family |
|---|---|---|
| Generator | gpt-oss-20b | OpenAI open-weight |
| Main judge (README scores) | Gemini 2.5 Flash | Google |
| Second judge (calibration only) | Qwen3.8-27B on Groq | Alibaba Qwen |

Both judges use the same written rubric (`eval/judge.py`) and are given no worked examples.
The judge counts the factual claims in an answer and how many of them the retrieved context
supports. Faithfulness is supported claims divided by all claims. Relevance is 0, 0.5 or 1.
The judges come from a different model family than the generator, because LLM judges tend
to favour text written by their own model [3, 4].

## Set

[`eval_results/calibration/set_v1.jsonl`](../eval_results/calibration/set_v1.jsonl) has
100 items. It was built by `scripts/calib_build.py` (seed 0, no LLM).

- **70 real answers** from the Faz 2 run 1, both profiles. The items are stratified by
  question type × profile: rag 15 + 15, analyst 11 + 11, hybrid 9 + 9.
- **30 corrupted answers**, 10 per type. Each corruption is either a changed number or an
  appended claim whose keyword is absent from the context: rag 2 number + 8 claim, analyst
  5 + 5, hybrid 5 + 5. All 30 count as "not fully faithful".

Golden-set questions only reach this set through the answers already produced in Faz 2. None
of them enter any prompt, the index or the demo.

## Method

Faithfulness scores are mapped to three levels: 1.0 = faithful, ≥ 0.5 = partial,
< 0.5 = unfaithful. Relevance 0 / 0.5 / 1 maps to three levels as well. Agreement is
measured with linear-weighted Cohen's kappa; with two levels this is plain Cohen's kappa.
Each kappa has a 95% bootstrap interval over items (B = 10,000, seed 0, percentile).

- The three-level faithfulness and relevance metrics use the 70 real answers only.
- The binary metric (fully faithful or not) uses all 100 items.
- Detection counts a corrupted answer as caught when the judge scores it below 1.0.

**Order of decisions (disclosed).** The scale first gave every corrupted answer the level
"unfaithful". That was changed on 2026-12-04, after the judges' scores on the corrupted
answers had been seen and before any human label existed. Most corruptions add one invented
claim to many supported ones, which the scale's own definition calls "partial". On the old
scale, exact agreement with "unfaithful" was 0.23 even though the judges had flagged the
answers. The split into three-level metrics on real answers plus the binary metric on all
100 was made then.

## Results

| Metric | n | Exact agreement | Kappa (95% CI) |
|---|---|---|---|
| Fully faithful or not (binary) | 100 | 0.86 | 0.72 (0.58–0.84) |
| Faithfulness, three levels | 70 real | 0.74 | 0.58 (0.39–0.74) |
| Relevance, three levels | 70 real | 0.89 | 0.67 (0.45–0.86) |

| Corrupted answers caught | Gemini | Qwen |
|---|---|---|
| Out of 30 | 29 | 30 |

The binary kappa is helped by the corrupted items, which both judges flag. On the real
answers alone, the judges agree less: kappa 0.58 for three-level faithfulness. Most of the
disagreement is about partial versus faithful. On 8 answers Gemini says partial and Qwen
says faithful; on 5 answers it is the other way round. This matches the earlier finding that
claim counts vary between judges (STATUS B17, B20). The disagreeing items are listed in the
JSON file.

## Limitations

- **No human reference.** Without a human reference, agreement between two judges shows
  only that the judges are consistent with each other. A study across 20 NLP tasks found that
  LLM judges match humans well on some tasks and poorly on others, and recommends checking
  them against human judgments before use [5]. That check has not been done here.
- **The corruption test is narrow.** It checks two kinds of error, a changed number and an
  appended claim. Perturbation studies show that judges miss many other kinds of error [6].
  Catching 29 or 30 of these 30 does not show the judges would catch subtler problems.
- **Small samples.** With 70 and 100 items the intervals are wide.

**How to close the gap:** label a stratified sample of the 70 real answers with
`scripts/label_app.py`. The app hides judge scores, profile and item ids. Then rerun
`eval/calibrate.py`. Labels are appended to `eval_results/calibration/labels_v1.jsonl`, and
the script adds the human pairs automatically. A single consistent expert labeller is the
usual practitioner advice [7].

## Sources

1. Zheng et al., *Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena*, NeurIPS 2023 Datasets and Benchmarks. Strong judges reach over 80% agreement with humans, about the same as humans with each other. The paper also documents position, verbosity and self-enhancement bias. https://arxiv.org/abs/2306.05685
2. Liu et al., *G-Eval: NLG Evaluation using GPT-4 with Better Human Alignment*, EMNLP 2023. Rubric-based GPT-4 scoring reached Spearman 0.514 with humans on summarization. The paper notes possible bias towards LLM-written text. https://arxiv.org/abs/2303.16634
3. Verga et al., *Replacing Judges with Juries: Evaluating LLM Generations with a Panel of Diverse Models*, 2024. A panel of judges from disjoint model families reduces single-model bias. https://arxiv.org/abs/2404.18796
4. Panickssery et al., *LLM Evaluators Recognize and Favor Their Own Generations*, NeurIPS 2024. https://arxiv.org/abs/2404.13076
5. Bavaresco et al., *LLMs instead of Human Judges? A Large Scale Empirical Study across 20 NLP Evaluation Tasks*, ACL 2025. https://aclanthology.org/2025.acl-short.20
6. Doddapaneni et al., *Finding Blind Spots in Evaluator LLMs with Interpretable Checklists*, EMNLP 2024. Across 2,400 perturbed answers, evaluators missed the quality drop in more than half of the cases on average. https://arxiv.org/abs/2406.13439
7. Husain, *Creating a LLM-as-a-Judge That Drives Business Results*, 2024 (practitioner blog). Recommends aligning the judge with one principal domain expert. https://hamel.dev/blog/posts/llm-judge/
