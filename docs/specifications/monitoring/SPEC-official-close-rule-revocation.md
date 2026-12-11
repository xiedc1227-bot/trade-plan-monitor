# Schema 10 official-close rule revocation

An ordinary Schema 10 `BUY` rule may carry `official_close_revocation` with `trade_date` and `price_fen`. The rule ID owns the condition. Only the nominal official close for the defined exchange session can trigger it, using strict `LT`. Omission preserves existing plan bytes and hashes.

## Source review

The registered human supplement binds the original source bytes, the first obligation ID, the complete candidate content hash, the full field value and the exact `BUY` owner. The verifier checks the full withdrawal statement, including the strict comparison, the threshold and the instruction to remain flat and cancel the rule. An incomplete or unbound statement stays unresolved.

## Official evidence and execution

The production adapter selects the exact symbol and trading date from its captured official daily bars. It can request the owned day separately when the rolling daily window does not contain it. The provider's official unadjusted close is admissible only for an open, unsuspended exchange day and only when its receipt is at or after 15:00 Shanghai time and no later than the evaluation cutoff. The active-plan writer fence and current source review govern persistence and withdrawal. QFQ prices, provisional bars, and mismatched or unavailable observations cannot trigger the withdrawal.

From the scheduled session close, unavailable evidence blocks the owning `BUY` rule until the result is established. A qualifying close permanently withdraws the rule and prevents its `BUY`, notification and simulation authority. The durable receipt retains the exact owner and official close. Inventory, unrelated rules and the separate persistent all-plan buy suspension keep their existing semantics.

## Reviewed recovery

A successor needs a different rule ID in a reviewed plan version and a `revocation_recovery` that binds the exact predecessor plan version and its stored withdrawal. The review writer freezes the complete source and receipt ownership. Activation rereads the independent review binding and the stored evidence. The withdrawn rule stays revoked.

This scope admits recovery from a single exact reviewed withdrawal. A successor whose authority requires multiple historical withdrawals remains blocked until a reviewed contract can represent all owners. Schema 10 public frozen replay remains unavailable. These changes add local schema migration `0031_official_close_revocation`. Downgrade rejects removal when withdrawal or recovery evidence exists.

`GET /api/v1/plan-editor-schema` supplies the Schema 10 fields in `buySuspensionCandidateSchema`. Both monitor profiles retain the existing OpenAPI dictionary and generated TypeScript shapes. [Unified plan contract](SPEC-unified-plan.md)
