# ADR 0013 — Stack: VLM escalation tier (gate D13)

Date: 2026-07-11
Status: accepted — amended by ADR 0014: the §11 dataset this cites was removed with write-back; a future VLM needs another benchmark.
Milestone: M7

## Decision

**None for now** (the spec's default). The residual human-review rate is ~7%
of groups and every flagged case degrades safely to a human. The §11 dataset
M7 builds is the benchmark corpus that would justify a VLM later; first
candidate per spec: Qwen2.5-VL 3B (Apache-2.0, native boxes), always grounded
and human-confirmed, cloud LLMs off by default (§5.1).

## Chosen by

User at the M7 gate (accepted the recommended default).
