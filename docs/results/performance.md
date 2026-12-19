# Performance (NFR: answer under 5 seconds)

Run 2026-12-19T16:53:24 with `python scripts/perf.py --model groq` against the app running in Docker on one
laptop, free-tier models, one question at a time. Times are measured by the client: from sending the question
to having the full, checked answer with citations.

| | Median | 95th percentile | Max | Result |
|---|---|---|---|---|
| Answer time (12 questions) | 918 ms | 1,286 ms | 1,454 ms | **pass** (under 5 s) |
| Plain api, no model (30 requests) | 6 ms | 8 ms | 8 ms | |

Uploads (read, chunk, embed with bge-m3 on the CPU): refund-policy.pdf 278 ms, hostel-rules.pdf 125 ms.

| Language | Question | Time (ms) | Model | Cited |
|---|---|---|---|---|
| en | How much is refunded if a lab test is cancelled before the sample is collected? | 1,017 | groq:openai/gpt-oss-120b | yes |
| en | What time do the hostel gates close at night? | 612 | groq:openai/gpt-oss-120b | yes |
| te | ల్యాబ్ టెస్ట్ రద్దు చేస్తే ఎంత రీఫండ్ వస్తుంది? | 1,111 | groq:openai/gpt-oss-120b | yes |
| hi | हॉस्टल का गेट रात को कितने बजे बंद होता है? | 840 | groq:openai/gpt-oss-120b | yes |
| te-latn | lab test cancel chesthe refund enta vastundi? | 1,454 | groq:openai/gpt-oss-120b | yes |
| hi-latn | hostel mein guest ko kitne baje tak rukne ki anumati hai? | 744 | groq:openai/gpt-oss-120b | yes |
| en | Is a consultation fee refundable after the doctor has seen the patient? | 767 | groq:openai/gpt-oss-120b | yes |
| en | Can students cook in their hostel rooms? | 605 | groq:openai/gpt-oss-120b | no |
| te | హాస్టల్‌లో అతిథులు ఎంతసేపు ఉండవచ్చు? | 995 | groq:openai/gpt-oss-120b | yes |
| hi | सैंपल लेने के बाद टेस्ट रद्द करने पर रिफ़ंड मिलता है? | 1,111 | groq:openai/gpt-oss-120b | yes |
| en | Is there an ATM in the clinic? | 1,149 | gemini:gemini-2.5-flash | no |
| en | How long does a refund take to reach my account? | 808 | groq:openai/gpt-oss-120b | yes |

`te-latn` and `hi-latn` are Telugu and Hindi typed in English letters. Questions the documents do not answer
are refused ("I don't know based on the connected sources"), so they have no citation by design. When the
free Groq tier asks the app to slow down, a chat answer does not wait more than 2 seconds: the next model
(Gemini) answers instead, so the user still gets an answer in about a second.
