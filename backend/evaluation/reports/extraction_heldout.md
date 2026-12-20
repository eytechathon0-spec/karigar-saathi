# Fact extraction evaluation: heldout

Generated 2026-12-20 from `evaluation/heldout_cases.yaml` (25 utterances, DEMO DATA).
Text-only: these utterances stand in for speech-recogniser output. Audio accuracy is measured separately
by `run_asr_eval.py`.

## Summary

| System | Precision | Recall | F1 | Utterances fully correct | Time per utterance |
| --- | --- | --- | --- | --- | --- |
| Karigar Saathi extractor | 100.0% | 93.5% | 96.7% | 23/25 | 0.08 ms |
| Keyword baseline | 76.2% | 51.6% | 61.5% | 11/25 | 0.02 ms |

## By condition

| Condition | Utterances | System F1 | Baseline F1 |
| --- | --- | --- | --- |
| asr_noise | 4 | 88.9% | 66.7% |
| clean_hinglish | 5 | 100.0% | 76.9% |
| code_mixed | 2 | 100.0% | 50.0% |
| devanagari | 4 | 88.9% | 75.0% |
| distractor | 1 | 100.0% | 0.0% |
| english | 4 | 100.0% | 60.0% |
| negation | 2 | 100.0% | 0.0% |
| short_answer | 3 | 100.0% | 50.0% |

## By fact

| Fact | System precision | System recall | Baseline F1 |
| --- | --- | --- | --- |
| aadhaar_available | 100.0% | 100.0% | 100.0% |
| annual_turnover | 100.0% | 100.0% | 83.3% |
| ecommerce_sales | 100.0% | 75.0% | 57.1% |
| existing_gst_registration | 100.0% | 100.0% | 0.0% |
| inter_state_sales | 100.0% | 100.0% | 57.1% |
| manufacturing_method | 100.0% | 100.0% | 60.0% |
| pan_available | 100.0% | 100.0% | 0.0% |
| state | 100.0% | 66.7% | 0.0% |
| supply_category | 100.0% | 100.0% | 75.0% |

## Failed cases (Karigar Saathi extractor)

- **T06** `हम रामपुर में रहते हैं और लखनऊ तक माल भेजते हैं।`: state: missed, expected 'Uttar Pradesh'
- **T15** `amazan pe nahi bechte`: ecommerce_sales: missed, expected False

## How to read this

- The baseline matches keywords only: no negation, no roles for places, no context from the current question.
- A wrong value counts as both a false positive and a false negative.
- Values extracted below the 0.6 confidence threshold are not counted, because the assistant asks the user
  to confirm them instead of using them.
