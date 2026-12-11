# Schema 10 intraday pressure restriction

`pressure_no_chase` is an optional field on a Schema 10 `BUY` rule. It accepts `TRADED_PRICE_TOUCH_UNTIL_CLOSE` and requires an explicit `levels.pressure` range. Omission preserves the stored plan and draft bytes and hashes.

## Source review

The registered supplement binds the original source bytes, the first obligation ID, the complete candidate content hash, the single owning `BUY` rule and the exact field value. Review verifies both the pressure range and the no-chase instruction, including the reviewed endpoints. An unresolved or unbound field blocks source coverage for the restriction. The extraction prompt leaves the field unresolved pending this review.

## Evaluation and activation

A verified trade inside the pressure range activates the restriction for the rest of the exchange session, including the midday break. An in-session clear result requires complete traded-price coverage from the start of the session through the evaluation time. Five-minute candles and OHLC summaries cannot establish a traded-price touch. The restriction ends at the session close.

This scope supports draft storage, source review and deterministic evaluation of supplied trade observations. The application currently lacks a trusted production feed for those observations. The activation readiness check reports `PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED`, and the activation writer rejects plans that carry the restriction even after source approval. A registered supplement grants source coverage for this restriction only.

## API contract

`GET /api/v1/plan-editor-schema` serves the updated Schema 10 model in `buySuspensionCandidateSchema`. Both OpenAPI profiles describe that member as a schema dictionary and both generated TypeScript clients consume it dynamically. Regeneration preserves all four artifact hashes. [Unified plan contract](SPEC-unified-plan.md)
