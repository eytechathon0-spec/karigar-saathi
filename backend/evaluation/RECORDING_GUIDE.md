# Recording guide for the speech evaluation

The speech score is 20% of the judging. These recordings give real numbers for it: word error rate,
fact accuracy, latency and cost, compared across configurations.

## Who and how many

- At least 4 speakers from the team, mixing genders and accents. More is better.
- Each speaker records the 15 sentences below in **two conditions**: a quiet room, and with real background
  noise (street, fan, TV or a workshop). That gives 120 clips for 4 speakers.
- Use a phone's normal voice recorder. Hold it where a user would. Save as `.m4a`, `.mp3`, `.wav` or `.webm`.
- Everyone must agree to their voice being used for testing. Recordings stay in `evaluation/audio/`,
  which Git ignores, so they are never pushed.

## File names

`<clip id>_<speaker>_<condition>.m4a`, for example `A01_S1_quiet.m4a` and `A01_S1_noise.m4a`.

## Sentences

Say them naturally. Hesitations are fine. If you change a word, write what you actually said in the manifest.

| ID | Language code | Say | Expected facts |
| --- | --- | --- | --- |
| A01 | hi-Latn | Main Moradabad mein peetal ka artware haath se banata hoon. | state, manufacturing_method handmade, supply goods |
| A02 | hi-Latn | Jaipur aur Delhi bhi maal bhejta hoon. (known_state Uttar Pradesh) | inter_state_sales true, supply goods |
| A03 | hi-Latn | Saal ka turnover pandrah lakh hai. | annual_turnover 1500000 |
| A04 | hi-Latn | Amazon ya Flipkart pe nahi bechta. | ecommerce_sales false |
| A05 | hi-Latn | Machine se press karke diye banata hoon. | manufacturing_method machine, supply goods |
| A06 | hi-Latn | PAN card hai, aadhaar bhi hai. | pan_available true, aadhaar_available true |
| A07 | hi-Latn | Sirf Moradabad mein hi maal bechta hoon. | state, inter_state_sales false, supply goods |
| A08 | hi | मैं मुरादाबाद में पीतल का सामान हाथ से बनाता हूँ। | state, handmade, goods |
| A09 | hi | सालाना बिक्री पच्चीस लाख है। | annual_turnover 2500000 |
| A10 | hi | ऑनलाइन नहीं बेचता, सिर्फ दुकान से। | ecommerce_sales false |
| A11 | en | I make handmade brass artware and ship it to Jaipur. (known_state Uttar Pradesh) | handmade, inter_state true, goods |
| A12 | en | Our annual turnover is about thirty two lakh rupees. | annual_turnover 3200000 |
| A13 | hi-Latn | Mera GST number pehle se hai. | existing_gst_registration true |
| A14 | hi-Latn | Assi percent kaam haath se hota hai. | manufacturing_method mixed, handmade_percentage 80 |
| A15 | hi-Latn | haan (answer to "Do you sell to other states?", expected_question inter_state_sales) | inter_state_sales true |

## Manifest

Copy `asr_manifest.example.yaml` to `audio/manifest.yaml` and add one entry per file with `id`, `file`,
`language`, `condition`, `speaker`, `reference` (the exact words) and `expect`.

## Run

```bash
cd backend
python -m evaluation.run_asr_eval                        # needs KS_GROQ_API_KEY in backend/.env
python -m evaluation.run_asr_eval --noise 0.03           # adds synthetic pink noise to every clip (needs ffmpeg)
python -m evaluation.run_asr_eval --models whisper-large-v3-turbo --no-ablation
```

The report is written to `evaluation/reports/asr_report.md`. It compares Whisper large-v3 with and without
the domain prompt, and large-v3 against large-v3-turbo, so the slides can show what each choice buys.
Put the failed clips in the presentation too: the criterion asks for failure disclosure.
