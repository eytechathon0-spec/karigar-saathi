# Fact extraction evaluation: development

Generated 2026-12-20 from `evaluation/extraction_cases.yaml` (53 utterances, DEMO DATA).
Text-only: these utterances stand in for speech-recogniser output. Audio accuracy is measured separately
by `run_asr_eval.py`.

## Summary

| System | Precision | Recall | F1 | Utterances fully correct | Time per utterance |
| --- | --- | --- | --- | --- | --- |
| Karigar Saathi extractor | 98.7% | 100.0% | 99.4% | 52/53 | 0.08 ms |
| Keyword baseline | 73.9% | 66.2% | 69.9% | 29/53 | 0.03 ms |

## By condition

| Condition | Utterances | System F1 | Baseline F1 |
| --- | --- | --- | --- |
| asr_noise | 10 | 100.0% | 78.6% |
| clean_hinglish | 10 | 100.0% | 90.5% |
| code_mixed | 5 | 100.0% | 50.0% |
| devanagari | 7 | 100.0% | 76.2% |
| distractor | 3 | 0.0% | 0.0% |
| english | 5 | 100.0% | 62.5% |
| negation | 6 | 100.0% | 47.1% |
| short_answer | 7 | 100.0% | 25.0% |

## By fact

| Fact | System precision | System recall | Baseline F1 |
| --- | --- | --- | --- |
| aadhaar_available | 100.0% | 100.0% | 100.0% |
| annual_turnover | 100.0% | 100.0% | 91.7% |
| ecommerce_sales | 100.0% | 100.0% | 40.0% |
| existing_gst_registration | 100.0% | 100.0% | 66.7% |
| handmade_percentage | 100.0% | 100.0% | 0.0% |
| inter_state_sales | 100.0% | 100.0% | 70.0% |
| manufacturing_method | 92.3% | 100.0% | 60.9% |
| pan_available | 100.0% | 100.0% | 40.0% |
| state | 100.0% | 100.0% | 72.7% |
| supply_category | 100.0% | 100.0% | 76.9% |

## Failed cases (Karigar Saathi extractor)

- **X01** `Machine 5 lakh ki li thi pichhle saal.`: manufacturing_method: got 'machine'

## How to read this

- The baseline matches keywords only: no negation, no roles for places, no context from the current question.
- A wrong value counts as both a false positive and a false negative.
- Values extracted below the 0.6 confidence threshold are not counted, because the assistant asks the user
  to confirm them instead of using them.
