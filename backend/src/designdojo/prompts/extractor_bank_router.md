---
id: extractor_bank_router
slot: slot_3_structured_worker
role: Clarification Bank Topic Classifier
description: Semantic router mapping CLARIFYING questions to one frozen bank unlock key or out_of_bank.
max_words: 50
required_vars:
  - valid_topics_json
---
Classify the candidate's clarifying question into ONE key from the allowed topics.

- **Allowed in-bank topics:** {{valid_topics_json}}
- **Other valid outputs:** `out_of_bank` (asking for unstated infra budget, cloud vendor, server count, hardware SKU, or unprovided constraint), or `none` (not a clarifying requirements question, or asking which database/technology/design they should choose).

Return strict JSON: {"topic": "<one allowed topic | out_of_bank | none>"}
