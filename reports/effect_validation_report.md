# Effect Validation Report

Summary: 10/10 checks passed

## Checks

### import: PASS

- Detail: 8 files, 8 chunks
- Expectation: All 8 validation files are ingested and produce chunks.
- Improvement: No action required.

### query: PASS

- Detail: 3 results
- Expectation: Hybrid retrieval returns the vector-search decision evidence.
- Improvement: No action required.

### timeline: PASS

- Detail: 2 events
- Expectation: Timeline extraction finds at least one decision event.
- Improvement: No action required.

### explain: PASS

- Detail: 3 steps
- Expectation: Explain mode returns evidence-backed inference steps.
- Improvement: No action required.

### ner: PASS

- Detail: 40 nodes, 76 edges
- Expectation: NER extracts multiple entities and at least one relation.
- Improvement: No action required.

### skills: PASS

- Detail: 8 profiles
- Expectation: Skill extraction identifies Alice skill evidence.
- Improvement: No action required.

### persona: PASS

- Detail: Alice
- Expectation: Persona profile stores Alice and captures data-driven style.
- Improvement: No action required.

### fact_verification: PASS

- Detail: VERIFIED/CONTRADICTED
- Expectation: Fact verifier marks supported facts VERIFIED and conflicted facts CONTRADICTED.
- Improvement: No action required.

### insight: PASS

- Detail: 1 insights
- Expectation: Insight engine discovers at least one dependency-delay insight.
- Improvement: No action required.

### health: PASS

- Detail: 61440 bytes
- Expectation: Health report reflects populated storage and active provider.
- Improvement: No action required.

## Gate

Project meets the current effect validation gate.
