# Peta lengkap proyek (PDF NLP_IR)

Stage 1 (this ZIP): raw corpus, source register, hash and extraction. Stage 2: quality + locked benchmark. 
Stage 3: B0-B6. 
Stage 4: A1-A7 and evaluations. 
Stage 5: API UI repeatability and report.

## Strict research checks
- Source register stores URLs, metadata, hash; manually complete publication version, reuse permissions, effective validity windows.
- Minimum 300 verified source documents; minimum 100 benchmark claims.
- 2 blinded annotators, adjudication, agreement, log.
- Test qrels evidence passage/document for answerable claims; unanswerable explicitly labelled.
- B0-B5 same base generator. B6 parent identical B4/B5.
- Min 3 independent runs subset test each configuration.
- 20 red-team examples: 5 injection, 5 policy/PII, 5 tool misuse, 5 robustness.
- End-to-end UI + API logs/trace and fallback.
