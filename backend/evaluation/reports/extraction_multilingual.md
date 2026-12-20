# Fact extraction evaluation: multilingual

Generated 2026-12-20 from `evaluation/multilingual_cases.yaml` (18 utterances, DEMO DATA).
Text-only: these utterances stand in for speech-recogniser output. Audio accuracy is measured separately
by `run_asr_eval.py`.

## Summary

| System | Precision | Recall | F1 | Utterances fully correct | Time per utterance |
| --- | --- | --- | --- | --- | --- |
| Karigar Saathi extractor | 100.0% | 3.0% | 5.9% | 1/18 | 0.12 ms |
| Keyword baseline | 100.0% | 6.1% | 11.4% | 1/18 | 0.01 ms |

## By condition

| Condition | Utterances | System F1 | Baseline F1 |
| --- | --- | --- | --- |
| bengali | 3 | 0.0% | 0.0% |
| gujarati | 2 | 0.0% | 0.0% |
| marathi | 2 | 40.0% | 66.7% |
| short_answer | 2 | 0.0% | 0.0% |
| tamil | 3 | 0.0% | 0.0% |
| telugu | 3 | 0.0% | 0.0% |
| urdu | 3 | 0.0% | 0.0% |

## By fact

| Fact | System precision | System recall | Baseline F1 |
| --- | --- | --- | --- |
| annual_turnover | 100.0% | 16.7% | 28.6% |
| ecommerce_sales | 100.0% | 0.0% | 0.0% |
| inter_state_sales | 100.0% | 0.0% | 0.0% |
| manufacturing_method | 100.0% | 0.0% | 0.0% |
| pan_available | 100.0% | 0.0% | 0.0% |
| state | 100.0% | 0.0% | 28.6% |
| supply_category | 100.0% | 0.0% | 0.0% |

## Failed cases (Karigar Saathi extractor)

- **M01** `நான் மொராதாபாதில் பித்தளைப் பொருட்களைக் கையால் செய்கிறேன்.`: manufacturing_method: missed, expected 'handmade'; state: missed, expected 'Uttar Pradesh'; supply_category: missed, expected 'goods'
- **M02** `ஆண்டு விற்பனை 15 லட்சம் ரூபாய்.`: annual_turnover: missed, expected 1500000
- **M03** `நான் ஆன்லைனில் விற்பதில்லை.`: ecommerce_sales: missed, expected False
- **M04** `আমি মোরাদাবাদে হাতে পিতলের জিনিস তৈরি করি।`: manufacturing_method: missed, expected 'handmade'; state: missed, expected 'Uttar Pradesh'; supply_category: missed, expected 'goods'
- **M05** `জয়পুর আর দিল্লিতে মাল পাঠাই।`: inter_state_sales: missed, expected True; supply_category: missed, expected 'goods'
- **M06** `বছরে বিক্রি প্রায় পঁচিশ লাখ টাকা।`: annual_turnover: missed, expected 2500000
- **M07** `میں مرادآباد میں ہاتھ سے پیتل کا سامان بناتا ہوں۔`: manufacturing_method: missed, expected 'handmade'; state: missed, expected 'Uttar Pradesh'; supply_category: missed, expected 'goods'
- **M08** `سالانہ کاروبار بیس لاکھ روپے ہے۔`: annual_turnover: missed, expected 2000000
- **M09** `میرے پاس پین کارڈ ہے۔`: pan_available: missed, expected True
- **M10** `मी मुरादाबादमध्ये हाताने पितळेच्या वस्तू बनवतो.`: manufacturing_method: missed, expected 'handmade'; state: missed, expected 'Uttar Pradesh'; supply_category: missed, expected 'goods'
- **M12** `હું મુરાદાબાદમાં હાથથી પિત્તળની વસ્તુઓ બનાવું છું.`: manufacturing_method: missed, expected 'handmade'; state: missed, expected 'Uttar Pradesh'; supply_category: missed, expected 'goods'
- **M13** `હું એમેઝોન પર વેચું છું.`: ecommerce_sales: missed, expected True; supply_category: missed, expected 'goods'
- **M14** `నేను మొరాదాబాద్‌లో చేతితో ఇత్తడి వస్తువులు తయారు చేస్తాను.`: manufacturing_method: missed, expected 'handmade'; state: missed, expected 'Uttar Pradesh'; supply_category: missed, expected 'goods'
- **M15** `సంవత్సర అమ్మకాలు 18 లక్షలు.`: annual_turnover: missed, expected 1800000
- **M16** `నేను ఇతర రాష్ట్రాలకు సరుకు పంపను.`: inter_state_sales: missed, expected False; supply_category: missed, expected 'goods'
- **M17** `இல்லை`: ecommerce_sales: missed, expected False
- **M18** `জানি না`: annual_turnover: missed, expected 'UNKNOWN'

## How to read this

- The baseline matches keywords only: no negation, no roles for places, no context from the current question.
- A wrong value counts as both a false positive and a false negative.
- Values extracted below the 0.6 confidence threshold are not counted, because the assistant asks the user
  to confirm them instead of using them.
