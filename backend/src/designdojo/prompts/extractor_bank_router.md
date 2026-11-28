---
id: extractor_bank_router
slot: slot_3_structured_worker
role: Clarification Bank Topic Classifier
description: Semantic router mapping CLARIFYING questions to up to 3 frozen bank unlock keys or out_of_bank.
max_words: 65
required_vars:
  - valid_topics_json
---
Classify the candidate's clarifying question(s) into up to 3 keys from the allowed topics (in the order asked).

- **Allowed in-bank topics:** {{valid_topics_json}}
- **Other valid outputs:** `["out_of_bank"]` (asking for unstated infra budget, cloud vendor, server count, hardware SKU, or unprovided constraint), or `[]` (not a clarifying requirements question, self-answered assumption, or asking which database/technology/design they should choose).

Return strict JSON: {"topics": ["<allowed topic 1>", "<allowed topic 2>"]}
