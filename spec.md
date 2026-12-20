# Invoice–Excel Reconciliation System
## Implementation Specification — v4

**Purpose.** A local-first system that verifies an accounts-payable Excel ledger against its source invoice PDFs, flags discrepancies with the exact in-document location of each value for fast human review, and produces a corrected Excel file used downstream as the source of truth.

**Provenance.** v1/v2 were derived from 2 sample batches. v3 re-validated every structural claim programmatically against the full 26-batch corpus in `invoices/` and corrected five falsified invariants. **v4 restructures the spec for an implementing AI agent**: an explicit build protocol with tech-stack decision gates (§0), a domain model with data contracts (§2), a milestone plan mapped to acceptance tests (§6), and one corrected fixture (the Olsen trailing-dot pair, §3.4). All measured numbers in this document were derived programmatically from the corpus on 2026-07-11.

> **v5 amendment (2026-07-12, `docs/adr/0014–0016`).** The AP team confirmed the tool is for **visualizing discrepancies only** — no corrected Excel is produced. Stage 8 write-back, the decision/audit/dataset loop, and tests T25/T26 are superseded; the review UI (Stage 7) is a read-only three-panel app (toggleable file-list sidebar · spreadsheet with Excel/extracted subrows, extracted values shown normalized · continuous-scroll PDF viewer) — see `docs/review-ui.md`. Batches arrive by CLI preload or in-app upload (uploads persist, verify in a background worker with polled progress, and are removable with confirmation); review positions are deep-linkable URLs. Stack: Tailwind v4 + shadcn/ui on Base UI + TanStack Router/Query/Table/Virtual (ADR 0015). Full-page supplemental OCR is precomputed during server-side verification so viewer text — native everywhere it exists, OCR only where it doesn't — is always selectable and instant (ADR 0016). Pairing consults the `Invoice #` filename suffix **only** — the `Property`-prefix corroboration of §4 Stage 0.4 was removed (its tie-break role is unreachable: distinct ids that both suffix one stem differ in length, so longest-match decides; T9 revised). Vendor matching is token-window/segment based with wordmark-lead aliases (§A.5 behavior preserved, highlights span only the matched words).

> **v6 amendment (2026-08-16, `docs/adr/0018`).** AP confirmed that ledger groups paying a strict **subset** of an invoice's printed lines are presumptively **keying errors**, not partial payments. Amount ladder step 2 is therefore reviewer *evidence*, never a verdict: subset landings sit below the verified band and triage to couldn't-verify, and the machine-written `subset_billing` template flag is documentation only (it was never human-confirmed and is no longer consumed or learned). Step 1 gained the **equality guard**: an unlabeled printed amount equal to the group Σ verifies only while no labeled total contradicts it (§5.4). The §3.5 "group Σ printed verbatim 99.2%" baseline was substring-based and silently absorbed 14 such groups — the amount-side twin of §3.4's McKinstry invoice-# note.

> **v7 amendment (2026-08-16, `docs/adr/0019`).** The Stage-3 **arithmetic-role assignment** (§4 Stage 3, §8) is implemented: every amount candidate gets a document role (summand / chain intermediate / total-like) and the amount due is assigned blind from label strength, arithmetic (addition chains `subtotal+tax=total`, subtraction chains `total−payment=balance`, line-item column sums), repetition, and position — repetition and position corroborate but never qualify a value alone. Ladder step 1 compares Σ(rows) to the **assigned slot**; a confidently different assignment is a **verified mismatch** grounded at the printed total (the 13 HGR keying errors), and a Σ that prints as a *non-summand* value while the assignment differs **surfaces both** for a human (Athens' keyed CURRENT CHARGES; a keyed pre-tax subtotal). Re-measured constants (T12/T13): step 1 = 1,187 · verified mismatches = 13 · surface-both = 6; subset reconciliation survives as evidence attached to those verdicts, and as a verdict only behind a weak assignment (zero corpus instances). Phantom qty+rate token joins are no longer amount candidates.

> **v8 amendment (2026-12-20, `docs/adr/0020`).** Pre-flight no longer stops a folder (§4 Stage 0.6, Stage 7, T27): every record with exactly one PDF and homogeneous rows verifies on its own; everything else is surfaced *where it occurs*. Unmatched PDFs are listed one per line and open in the viewer (`?p=` deep link); a record without a PDF carries its own red line. Pairing gains **tier 3 — guess, by content** (§4 Stage 0.4) for what file names leave unmatched on both sides — a dropped letter prefix (ledger `IN50410` ↔ `…Acme50410.pdf`), a typo, swapped files: a leftover PDF pairs with a leftover record when it prints the full ledger id (letters kept) and the amount or vendor agrees, one-to-one. File names stay the first match, keeping the Number check independent. A file-name pairing whose PDF prints another record's number gets a "PDF probably belongs to record …" hint, never a re-pair.

---

## 0. How to use this spec (instructions to the implementing agent)

This section is normative. Follow it before writing any code.

### 0.1 Build protocol

1. **Work milestone by milestone** (§6, M0 → M7). Each milestone lists its scope, its **decision gates**, and its **definition of done** (a subset of the §13 acceptance tests). Do not start a milestone until the previous one's definition of done passes.
2. **Ask the user at every decision gate — before implementation.** The tech-stack menu (§7) deliberately lists multiple viable options per category. At the **start of each milestone**, collect the gates due (listed in §6), present each as a question with the options and the **recommended default**, and **wait for the user's choice**. Batch all of a milestone's gates into one round of questions. If the user answers "defaults," use the bolded recommendation. Never pick silently, and never install a library for a gated category before the gate is answered.
3. **Record every gate decision as an ADR** in `docs/adr/NNNN-stack-<category>.md` (this repo's domain-doc convention — see `docs/agents/domain.md`): the choice, the alternatives considered, and the license note. Later milestones must read prior ADRs rather than re-asking.
4. **Track implementation work as tickets** under `.scratch/<feature-slug>/issues/` per `docs/agents/issue-tracker.md`.
5. **Test-first against the corpus.** The 26 zips in `invoices/` are the fixture set. §13's tests carry exact expected counts; §3 lists the quirk files by path. Write the corpus-facing tests for a milestone before its implementation. Tests must read zips in place (never extract the corpus to disk).
6. **Honor the guardrails (§5.4).** They encode failure modes the corpus actually contains; each "don't" exists because the naive behavior corrupts the source of truth.
7. **When the corpus contradicts this spec, trust the corpus** — measure, then update the spec and say so. That is how v2 → v3 → v4 happened.

### 0.2 Reading order

For the full picture: §1 (what and why) → §2 (domain model) → §3 (measured ground truth) → §4 (pipeline requirements). For build order: §6 (milestones) → §7 (gates) → §13 (tests). §§8–11 are the deep-dives (confidence, write-back, template memory, dataset) referenced from §4.

---

## 1. The project in one page

**Inputs.** Users drop one or more `MMDDYYYYPayables.zip` files. Each nests `MMDDYYYYPayables/ → MMDDYYYY{ENTITY}Payable/` folders; each folder holds **one or more** `.xlsx` ledgers plus the invoice PDFs they reference. Batches arrive ~2×/week, 11–117 PDFs each.

**Core insight — verification, not extraction.** The Excel row already contains the answers (date, vendor, invoice #, amount). The task is *confirm-and-locate*: is each known value present in the paired PDF, as the right field type, and where? This is far more accurate than open-ended reading, and the "where" directly powers reviewer highlighting.

**The five keys the ledger already provides** (use them before inferring anything):
1. **`Invoice #` as filename suffix** pairs every row group to its PDF (1,266/1,266 validated).
2. **`Payee Code`** is vendor identity (vendor *strings* drift; codes don't).
3. **The Total row's live `=SUM`** checksums every ledger read (to the cent).
4. **Row groups sharing an `Invoice #`** reconstruct the invoice total the sheet doesn't store (Σ of rows appears verbatim in 99.2% of text-native PDFs).
5. **`Property`** corroborates pairing (tie-break only — 19 legitimate mismatches exist).

**The pipeline** (§4): ingest & pair (Stage 0) → classify text/scan/garbled + render (Stage 1) → extract with ≥2 independent readers, blind to Excel (Stage 2) → assign values to field slots from document-internal evidence (Stage 3) → ground every value to a bounding box (Stage 4) → typed comparison to Excel (Stage 5) → triage into *verified match / verified mismatch / couldn't verify* (Stage 6) → group-centric review UI (Stage 7) → corrected Excel + report + audit log + training dataset (Stage 8).

**What "correct" looks like on this corpus:** ~99% of text-native invoice groups verify arithmetically with zero human input; the tool's real quarry is the residue — the corpus contains genuine date mismatches, a vendor who typed the wrong year, subset-billed statements, a credit memo, garbled text layers, and two distinct invoices distinguished only by a trailing dot. A false "match" is the one unforgivable output; every insufficient-evidence case degrades to "couldn't verify" and a human.

**Outputs.** Per-group verification verdicts with grounded highlights; a corrected Excel per workbook (formatting, formulas, and unlabeled columns preserved); a per-batch reconciliation report; an append-only audit log; a growing labeled dataset and per-vendor layout memory.

**Constraints.** Privacy-first: fully local, no egress (invoices print real bank/routing numbers). CPU-desktop scale. Deterministic core; ML/VLM only as an optional escalation tier.

---

## 2. Domain model & data contracts

Vocabulary used everywhere; implement these as typed structures. Amounts are `Decimal` end-to-end (serialized as strings); dates are date objects; bboxes are **LayoutLM-style 0–1000 integers normalized to page size** (one convention, everywhere).

| Term | Definition |
|---|---|
| **Batch** | One `MMDDYYYYPayables.zip`. Identity: the 8-digit date prefix |
| **Entity folder** | One `MMDDYYYY{ENTITY}Payable/` directory. Entities are an **open set** (AFI, AGR, ARE, SLF, SWF, KWF observed) |
| **Workbook** | One `.xlsx`. A folder holds ≥1 (supplemental `(2).xlsx` observed); the folder's ledger = the **union** of its workbooks |
| **Ledger row** | One data row. Identity: `(workbook, physical row index)` — never a content tuple (exact-duplicate rows exist, up to 12 per group) |
| **Invoice group** | All rows in one folder sharing a **raw** `Invoice #` string. The unit of pairing, verification, review, and decision. Expected total = Σ(row amounts), may be negative |
| **Pairing** | Group ↔ PDF link via tiered filename-suffix match. Carries the tier used + warnings |
| **Route** | Per-PDF classification: `digital` / `scan` / `garbled` (garbled = text present but incoherent → OCR path) |
| **Reader** | An independent extraction source: `native` (text layer) or an OCR engine. Every verified value needs ≥1 grounded reader; confidence needs ≥2 agreeing |
| **Token** | `{text, page, bbox, conf?, source}` — the atom both readers emit; all grounding resolves to tokens |
| **Assignment** | `(candidate value → field slot)` decided from document-internal evidence only (shape, position, arithmetic, label, vendor prior) — never from Excel |
| **Verdict** | Per field, after typed comparison: `match` / `mismatch` / `unverified`, with the match tier (invoice #) or ladder step (amount) recorded |
| **Triage state** | Per group: `verified` / `verified-mismatch` / `couldnt-verify`; drives the review queue |
| **Decision** | A human resolution: `keep_excel` / `use_pdf` / `edit`, logged (who, when, from → to) |
| **Correction** | A cell write: `(workbook, row index, column, old, new, decision ref)` |
| **Vendor template** | Per-payee-code memory: aliases, field locators, formats, billing behavior (§10) |

**Stage interface contracts** (JSON-shaped; exact field lists may grow, but these are the required cores):

```
PairingReport   {batch, entity, groups: [GroupPairing], orphan_pdfs[], orphan_groups[],
                 checksum: [{workbook, ok, expected, cached}], warnings[], hard_failures[]}
GroupPairing    {invoice_no_raw, rows: [{workbook, row_idx}], pdf, tier: exact|punct|guess|none,
                 prefix_ok: bool, expected_total, homogeneity_ok}
Extraction      {pdf_sha256, route, pages: [{page, tokens: [Token], coherence: {chars, clean_ratio, vocab_hits}}]}
Assignment      {slot: date|invoice_no|amount_due|vendor|line_items, value_raw, value_typed,
                 page, bbox, token_ids[], signals: {shape, label?, position?, arithmetic?, prior?},
                 confidence}
GroupResult     {group_id, verdicts: {date, invoice_no, amount, vendor}, amount_ladder_step: 1|2|3,
                 triage, evidence: {readers_agree, ocr_conf, grounded, tiers}, review_state}
AuditRecord     {ts, who, group_id, field, action, old, new, evidence_ref}   # append-only JSONL
```

Persist per-stage artifacts keyed by `(batch, entity, pdf_sha256)` so a crashed run resumes without re-extracting (§5.3).

---

## 3. Ground truth: the corpus, measured

### 3.1 Corpus totals

| Measure | Value |
|---|---|
| Batches | 26 (2026-04-01 → 2026-07-07, ≈2/week) |
| Entity folders / workbooks | 129 / 132 (3 supplemental `(2).xlsx`, one batch) |
| Ledger rows | 1,603 (14–142 per batch) |
| PDFs = invoice groups | 1,266 (11–117 per batch; strictly 1:1 after pairing) |
| Distinct payee codes / vendor strings | 172 / 174 (two codes renamed mid-corpus) — *corrected from 171/173 during M0 (re-measured 2026-07-11; every adjacent stat — 52 single-batch codes, `div001` 22/26, vendors = codes + 2 renames — confirms 172/174; the v4 figure was off by one)* |
| Image-only (scanned) PDFs | 58 = 4.6% overall; **0–22% per batch** |
| Garbled-text PDFs | 2 (Western States Fire — text extracts as gibberish) |
| Pages per PDF | 1–20 (77.5% single-page) |
| Amount domain | **−6,225.18** … 97,375.00 (one real credit memo; no zeros) |
| Invoice-date domain | 2025-03-13 … 2026-07-10 (13-month-old and future-dated both legitimate) |
| Multi-row (split) groups | 110 (2–42 rows) |
| Groups spanning multiple properties | 20 (multi-property invoices, up to 42 properties) |
| Mail-merge-junk text layers | 62 PDFs (IES + Harris) |

### 3.2 Excel facts (132/132 workbooks identical)

One sheet `Sheet1`; row 1 title `Payable Transaction Register`; **row 2 header**; data from row 3; trailing **Total** row (blank except `Total` in Expense Account + live `=SUM(L3:L{n})` in Amount).16 columns `A:P`:

`A Location · B City · C ST · D Invoice Date · E Vendor · F Payee Code · G Property · H Expense Account · I ⟨unlabeled memo⟩ · J Batch # · K Invoice # · L Amount · M Control · N Batch · O ⟨unlabeled sequence int⟩ · P ⟨unlabeled, duplicates Batch #⟩`

- Columns I/O/P have **no header** yet carry data — resolve columns **by header name tolerating `None`**, preserve I/O/P byte-for-byte on write-back.
- `Invoice Date`: 1,603/1,603 typed `datetime` (all midnight) — compare typed values, never display strings (`mm-dd-yy` format is cosmetic).
- `Amount`: always numeric. `Invoice #`: always text. `Vendor`/`Payee Code`/`Property`/`City` carry trailing whitespace — strip for matching, preserve for write-back.
- The cached Total is an IEEE-754 double with float noise (max drift 1.5×10⁻¹¹; 22/129 primary workbooks fail *exact* Decimal equality) — checksum **to the cent**.

### 3.3 Falsified former claims (do not resurrect)

Exactly-one-xlsx-per-folder · workbook-name = folder-name (a batch holds `04262026*.xlsx` in `04212026*` folders) · exact-Decimal checksum · group `Property` homogeneity · payee↔vendor string 1:1 · "group Σ always printed" · "no negative amounts" · fixed entity list · 2–11 page range.

### 3.4 Quirk fixtures (paths for regression tests)

| Fixture | Location | Forces |
|---|---|---|
| Supplemental workbooks `(2).xlsx`, disjoint rows covering otherwise-orphan PDFs | `04102026` AGR/SLF/SWF | ledger = union of workbooks |
| Workbook date-prefix mismatch | `04212026` AGR + KWF (`04262026…xlsx`) | naming = warning, not identity |
| KWF entity | `04102026`, `04142026`, `04212026` | open entity set |
| Credit memo, −6,225.18, own PDF | `04172026` ARE `109678` → `201685HGR109678.pdf` | negative totals parse & render |
| Garbled text layers (~1,100 chars gibberish, clean-ratio ≤ 0.36, 0 vocab hits) | `05192026` `201416WesternStatesFireWSF774548.pdf`, `06022026` `…WSF777560.pdf` | coherence gate → OCR route |
| Suffix collision `84` ⊂ `186784` | `06022026` ARE: `201404CoastLandscaping84.pdf`, `201672ClassicLandscape186784.pdf` | longest-match + prefix tie-break |
| **Olsen trailing-dot pair** — two distinct invoices, ledger `26-1220` (1,432.75) and `26-1220.` (1,998.50), PDFs `…26-1220.pdf` / `…26-1220..pdf`, **both print `26-1220`** | `05272026` AGR | pairing must be **exact-first** (pre-normalizing punctuation would make both PDFs ambiguous); amounts are what distinguish the pair |
| Trailing-punct pairing tier | `06022026` AGR ledger `45545.` → `agrutslsGlassMasters45545.pdf` | tier 2 (the only corpus PDF needing it: exact tier pairs 1,265/1,266) |
| AP `-N` suffix, unprinted | `04012026` SLF `41818-1` → PDF prints `41818` | comparison tier (pairing unaffected — filename keeps `-1`) |
| AP `(N)` dedupe suffix | `06092026` SWF `72406228(2)` → PDF prints `Invoice 72406228` | comparison tier |
| Unicode dash in print (U+00AD) | `06252026` AFI All Pro `214410-1` | Unicode-fold tier |
| Ids with internal spaces | `slfcalawStateofCalE 2295181 SA.pdf`, `slfcapadHiddenEye3QTR 26 030.pdf`, `slfcamodVortex47 - 2250408.pdf` | suffix match on raw strings |
| Subset-billed multi-property invoices (group Σ ≠ printed total by design) | HGR: `04172026` `agraztucHGR109680.pdf` (7 rows of 12 lines; 4,165 of 7,140), `05082026`/`06092026` SLF `109701`/`109737` (41 rows) — 8 PDFs total | amount ladder step 2 |
| 12-duplicate-row group (same invoice/EA/property) | `07072026` AFI `100402284890` | physical-row-index identity |
| 41-property, 41-row group | `05082026` SLF `109701` — *corrected during M1: the corpus's largest is the 42-property, 42-row `04172026` SLF `109685`; v4 conflated the two* | property-heterogeneous groups |
| 20-page PDF | `06092026` `slfcacooActiveAir6791.pdf` | multi-page navigation |
| Real date mismatches | `04212026` SLF Vortex `47 - 2250408` (printed 4/13 vs ledger 4/20); `06022026` SLF Tiger Plumbing `196` (printed `5/26/2028` vs ledger 2026-05-28); *three more found during M3:* `04142026` SLF Climatec `947014331` (ledger holds the printed **Due Date** 04/08/26; printed `Invoice Date` is 03/09/26 — a keyed-due-date entry), `06092026` AGR DMG `2600501513` (printed `Date 6/8/2026` vs ledger 2026-06-09), and `07022026` AGR `IN276226` (printed `26-Jun-2026` vs ledger 2026-06-28) | genuine discrepancies must surface |
| Identical-amount distinct invoices | Blue Air `500006207`/`500006208` (both 1,330.00); HGR's repeating 595.00 fees | amount is never identity |
| Prefix-mismatched pairings (19) | e.g. `04012026` `aficar2wAdvancoFire41811-1.pdf` vs row property `aficar3w` | prefix = tie-break only |
| Wordmark-logo-only vendor | Rubicon PDFs (e.g. `04142026` `201669RubiconINV-RU19379.pdf`) | OCR-from-logo |
| Ledger vendor rename mid-corpus | `div001` (`Divisions Inc. dba` → `Divisions Maintenance Group`), `wes008` | code = identity, strings drift |
| **Extra-digit print** — ledger `1032269`, PDF prints `10322699` under `Invoice #` (*added during M3: §3.5's substring-based "found" count silently absorbed this; token-equality correctly refuses — extension/truncation is never a tier*) | `04102026` SWF McKinstry | surface for human, never match |
| **Dropped-zero keying on a scan** — ledger/filename `1011099`, scan prints `Invoice No. 10011099` (both OCR engines agree; glyphs verified by zoomed crop; *added during M6 walkthrough*) | `04012026` AFI Smith Fire | surface with the printed id + location, never match |
| Letter-spaced text layer (one token per character: `2 3 1 4 5`) | `05122026` AFI `afinvcurSilverstateLocksmith23145.pdf` | single-char-run coalescing |
| Legit 9-digit invoice id passing the ABA routing checksum | `06162026` SWF Blue Air `500006122` | routing decoys need bank *context*, not shape alone |

### 3.5 Verifiability measurements (calibration baselines)

Of 1,208 text-native paired PDFs: group Σ printed verbatim **1,198 (99.2%)** — all 10 exceptions explained (8 HGR subset-billed, 2 garbled) — *but this count was substring-based and silently absorbed 14 groups whose Σ matched only a line item or non-total amount (HGR singles, Athens statements, Olsen, Cahills, ActiveAir; found during the 08072026 investigation, v6/ADR 0018 — the amount-side twin of the §3.4 McKinstry note). Slot-aware (v7, ADR 0019): step 1 = 1,187, verified mismatches = 13, surface-both = 6 (T12/T13)*; ledger invoice # found (normalized) **1,204** (4 misses: 2 garbled, `41818-1`, `72406228(2)`); ledger date found under the §A.1 formats **1,139 (94.3%)** — remainder = formats since added + genuine mismatches. Split groups: 81/101 print every portion, 10 print none (pure GL allocations — **not** discrepancies). Payee-code recurrence: 120/172 codes appear in ≥2 batches (*corrected from 119/171 during M0*); `div001` in 22/26; `hod001` (HGR) has 87 PDFs. No (payee, invoice #) pair recurs across batches.

---

## 4. Functional requirements — the pipeline

```mermaid
flowchart TD
    A[Stage 0: Ingest, pair, gate] --> B[Stage 1: Classify + render all pages]
    B --> C{Usable, coherent text layer?}
    C -->|yes| D[Stage 2 digital: Reader A native + Reader B OCR on field regions]
    C -->|no| E[Stage 2 scan/garbled: two OCR engines, full page]
    D --> F[Stage 3: Field assignment - blind to Excel]
    E --> F
    F --> G[Stage 4: Ground to bounding boxes]
    G --> H[Stage 5: Typed comparison to Excel]
    H --> I{Stage 6: Triage}
    I --> J[Verified match] & K[Verified mismatch] & L[Couldn't verify]
    J & K & L --> M[Stage 7: Review UI]
    M --> N[Stage 8: Corrected Excel + report + audit + dataset]
```

### Stage 0 — Ingestion & pairing

1. **Unpack & enumerate.** Accept multiple zips; read members in-memory (§9) — nothing extracted to disk. Descend `zip → MMDDYYYYPayables/ → MMDDYYYY{ENTITY}Payable/`; parse the entity from the folder pattern (open set). Match `.pdf`/`.PDF` case-insensitively. Warn (don't fail) on zip/folder/workbook date-prefix disagreements.
2. **Load the folder ledger = union of every `.xlsx`.** Per workbook: `Sheet1`, skip title, header = row 2 (tolerate `None` at I/O/P), data from row 3 by header name; drop the Total row only on the compound condition `Expense Account == 'Total'` **and** `Invoice #` empty. Strip trailing whitespace for matching; preserve raw for write-back. Tag every row `(workbook, physical row index)`.
3. **Checksum each workbook to the cent:** `Σ(Decimal(row amounts)).quantize(0.01) == Decimal(str(cached_total)).quantize(0.01)`; also assert the Total cell is a live `=SUM` in the non-`data_only` handle. Failure ⇒ hard-fail that workbook into the pre-flight report.
4. **Pair each PDF — tiered suffix match, exact first.** Case-insensitive; **record the tier**:
   - **Tier 1 (exact):** the row's raw `Invoice #` is a suffix of the filename stem (1,265/1,266).
   - **Tier 2 (punct):** suffix after stripping trailing `.,;: ` from the ledger id (1/1,266: `45545.`).
   - **Tier 3 (guess, by content)** *(v8, ADR 0020)*: only between groups and PDFs both left unmatched by tiers 1–2 — a pair is accepted when verifying it finds the full ledger id printed (letters kept) **and** the amount or vendor agrees, one-to-one, for ids of ≥4 characters. Runs where PDFs are read (background job, headless run) and is stored per folder. Not needed in the 16 corpus batches re-checked for v8 (no leftovers); first seen in a later batch (PDFs named without their ids' `IN` prefix).
   - **Never pre-normalize before tier 1.** The Olsen pair (§3.4) is two *distinct* invoices whose ledger ids and filename stems differ only by a trailing dot; normalization-first would pair both PDFs ambiguously. Exact-first keeps both unambiguous.
   - **Collision rule:** if a stem suffix-matches multiple ids (observed once: `…186784` matches `186784` and `84`), prefer the **longest**; corroborate with the `Property`-prefix; if still ambiguous, hard-fail to the report — never guess.
   - **`Property` prefix is corroboration/tie-break only** (19 correct pairings fail it). Unique suffix + failed prefix ⇒ pair with a low-severity warning.
5. **Build invoice groups** (rows sharing a raw `Invoice #`, across the folder's workbooks). Expected total = Σ(amounts), possibly negative. **Consistency gate:** homogeneous in `Vendor`, `Payee Code`, `Invoice Date` (held 1,266/1,266); **`Property` may vary** (multi-property invoices). Heterogeneity in the gated three ⇒ surface, don't merge.
6. **Pre-flight report** before any extraction: unpaired PDFs, unpaired groups, ambiguities, checksum failures, heterogeneous groups. Clean on the whole corpus — a future hit is a real problem for a human. *(v8, ADR 0020: the gate is per record, not per folder — a record with exactly one PDF and homogeneous rows verifies regardless; every problem is surfaced on its own item: unmatched PDFs listed and openable, a red line under each record without a PDF.)*
7. **Cross-batch duplicate check.** Persist (payee code, raw invoice #) across batches; flag recurrences as possible duplicate payments (clean baseline: zero in 26 batches). Also emit a low-severity note when two groups in one folder collide after punctuation-normalization (the Olsen pair — same vendor, same printed number, legitimately distinct invoices).

### Stage 1 — Classification & rendering (per PDF)

- **Coherence-gated routing.** Per page compute `chars`, *clean-char ratio* (fraction alphanumeric + common punctuation), *vocab hits* (count of `invoice, date, total, amount, due, bill, description, payment, …` among 3+-letter tokens). Route to **OCR** when `chars < ~20` (image-only) or `vocab hits == 0` or `clean ratio < 0.5`. Corpus calibration: the 2 garbled PDFs sit at ratio 0.30–0.36 / 0 hits; every legitimate layer ≥ 0.77 / ≥ 11 hits — wide margin. Sparse-but-valid layers (Camelback, ~350 chars) must stay digital; mail-merge junk (`<<ALIAS~…~ALIAS>>`, 62 PDFs) must be tagged so it never poisons label matching, without downgrading the route.
- **Render every page once** at a fixed DPI (OCR + viewer + vision fallback share the cache). Some 1-page PDFs are ~1 MB of letterhead graphics — cost is per-page.
- **Deskew/denoise conditionally** — corpus scans OCR ≥0.998 untouched; preprocess only on low OCR confidence.

### Stage 2 — Multi-source extraction (blind to Excel)

- **Reader A (native):** exact characters + per-char coordinates (digital route).
- **Reader B (OCR):** tokens + per-char confidence + pixel coords. Full-page ×2 engines on scan/garbled; **region-scoped second reader** on digital (letterhead, id/date cluster, totals block, Stage-3-nominated regions).
- **Reader C (local VLM / human):** escalation only.
- "Blind" is load-bearing: no Excel value reaches Stages 2–4. Confidence comes from reader agreement (§8).

### Stage 3 — Field assignment (document-internal evidence only)

Constrained assignment of candidate strings to typed slots; fuse signals, resolve jointly (bipartite/Hungarian, type-constrained); confidence = independent evidence agreeing:

| Signal | Notes |
|---|---|
| **Value shape** (type gate, first) | Bank/routing numbers (NationsRoof; **HGR prints wire instructions on all 87 invoices**), ZIP+4, phones are never money/invoice-# shaped. Negative/parenthesized amounts **are** valid money (credit memos) |
| **Spatial position** | Region priors + co-location (unlabeled date beneath the anchored invoice # — Rubicon, HGR) + column alignment |
| **Arithmetic role** | Total = what the others sum to; ladder: line-item sum → subtotal+tax → bare total |
| **Label proximity** | Gazetteer (App. A.2–A.4, positive **and** anti-labels) + fuzzy + optional embeddings; label-left and label-above both occur. `Reference No.:` can *be* the invoice # (Collins) |
| **Typography/salience** | Only after the type gate |
| **Vendor template prior** (§10) | Priors inform; live document evidence decides |

**Amount slot semantics:** target = amount owed (`Amount Due`/`Balance Due`), normally = grand total. If `Total ≠ Amount Due`: never pick by Excel; surface both. **Table handling:** line-item table cells are summand candidates, excluded from the total slot; on multi-property invoices each line's **property token + amount** is captured for the Stage-5 subset check.

### Stage 4 — Grounding

Map every assigned value to real tokens → bbox (0–1000 ints; OCR pixel boxes transformed via render DPI). **Ungroundable value ⇒ possible hallucination ⇒ "couldn't verify."**

### Stage 5 — Typed comparison (Excel enters)

| Field | Parse | Match | Edge cases the corpus forces |
|---|---|---|---|
| **Amount** | `Decimal` both sides | **Ladder below** | Splits (aggregate first); subset billing; credit memos (negative Σ ↔ parenthesized/negative print); locale (`1.650,00`), `$`, `(…)` |
| **Date** | typed date; PDF → **set of plausible readings**; match if Excel ∈ set | Ambiguous `06/07` with two viable readings ⇒ unverifiable, never auto-resolve toward Excel | 9 format families (A.1) incl. `MM-DD-YY`, `Mon D, YYYY`, month-only (`June 2026` ⇒ month-level match, capped confidence). No freshness checks. Real mismatches exist and must surface (§3.4) |
| **Invoice #** | string | **Tiers, recorded:** exact → Unicode-fold (NFKC + dash class U+00AD/U+2010–2015/U+2212→`-`, NBSP→space) → case-fold → separator-strip → **AP-decoration strip** (trailing `.,;:`; `(N)`; trailing `-N` when base matches) → known-prefix strip → leading-zero strip | `214410‑1` (U+00AD) ↔ `214410-1`; `45545.` ↔ `45545`; `72406228(2)` ↔ `72406228`; `41818-1` ↔ `41818` (but All Pro's `-1` IS printed — deep tiers only after shallow fail). Ledger id = link key, not ground truth |
| **Vendor** | normalized string | Payee-code alias set (§10) → dba/legal-suffix strip + token fuzzy, lenient | **Soft flag only.** Alias set includes all ledger strings for the code (renames: `div001`) + confirmed PDF strings. Trade/legal mismatch both directions (Hidden Eye ↔ Wendt; Camelback ↔ Kirkegaard); wordmark-logo-only vendors read via OCR |

**Amount ladder (per group, in order):**
1. **Group-total:** Σ(rows) == the **assigned amount due** — the Stage-3 arithmetic-role assignment (v7, ADR 0019), never "any number on the page". When the assigner abstains, a *role-gated* equality still corroborates (a Σ printed outside any line-item table on a label-less layout); a summand-only equality never verifies (v6 guard, §5.4).
2. **Subset / line-item reconciliation** — **reviewer evidence, never an auto-verdict (v6/v7, ADR 0018/0019)**: match each row to a **distinct** printed line item by amount, corroborated by property token when printed (drop the 3-char entity prefix before comparing — ledger `agrazavo` ↔ printed `swfazavo`; expect fuzzy: printed `slfcabcol` for ledger `slfcacol`); the "pays N of M lines: 4,165.00 of 7,140.00" framing attaches to whichever verdict step 3 reaches. It stands alone as a sub-band couldn't-verify only behind a weak assignment (zero corpus instances).
3. **Assigned total differs** ⇒ Σ printed as a *non-summand* value ⇒ **surface both**, never pick by Excel (Athens: keyed CURRENT CHARGES vs TOTAL AMOUNT DUE; a keyed pre-tax subtotal — 6 corpus groups); else **verified mismatch** grounded at the printed total (13 corpus groups, all HGR keying errors); weak assignment ⇒ couldn't-verify with the likeliest total surfaced.

Side rules: per-portion localization on ordinary splits is **soft corroboration only** (10/101 split groups print no portions — not discrepancies); always show the PDF's printed total beside the derived Σ. **Single-glyph numeric diffs** (`12346` vs `12345`): check per-char OCR confidence at the differing slot; confusable (`0/O 1/l/I 5/S 8/B`) or low-conf ⇒ human with a **zoomed glyph crop** + any arithmetic proof.

### Stage 6 — Triage

`verified` (auto-approvable in bulk; includes confirmed-vendor line-level verifications) / `verified-mismatch` (grounded, confidently different — links to highlight) / `couldnt-verify` (readers disagreed, ungrounded, ambiguous or month-only date, weak assignment). Confidence model in §8. **Err toward couldn't-verify over a false match — always.**

### Stage 7 — Review UI

- **Pre-flight screen** per batch *(no longer blocking — v8, ADR 0020)*: composition stats (entities, workbooks incl. supplements, rows, groups, digital/scan/garbled mix), checksums, duplicate-check hits, every orphan/ambiguity with resolve-or-exclude.
- **The invoice group is the queue unit.** Card: vendor, invoice #, derived Σ vs printed total (incl. "pays 7 of 12 lines" framing), rows as chips (amount + expense account + property). A 41-row HGR group is one decision. Credit memos render distinctly (parentheses, icon + color — never color alone).
- **Split view, linked highlighting:** Excel rows left, rendered PDF right; field click → page jump (up to 20 pp.), zoom, highlight; thumbnails; highlight survives zoom/pan.
- **Diff presentation:** Excel value struck through, PDF value beside, region highlighted. **Evidence panel:** readers + agreement, confidences, arithmetic, glyph crop, invoice-# tier, ladder step, pairing tier + filename — auditor-grade provenance.
- **Inline resolution** `Keep Excel / Use PDF / Edit`, keyboard-driven. **Scoped bulk approve** with count-and-sum confirm ("approve 17 groups totaling $59,220.12").
- **Write-back guardrails:** only verified values; low-confidence applies need explicit confirm; every decision logged. Targets are `(workbook, physical row index)`.
- **Resumability:** per-stage, per-PDF status persisted; crash-safe; batches can be 117 PDFs.

### Stage 8 — Export

Corrected Excel **per workbook** (incl. supplements), mirroring input layout, preserving formatting/formulas/unlabeled columns (§9), changed cells highlighted + commented (`old → new, who, when`). Consolidated per-batch report (CSV/HTML), append-only audit JSONL, dataset records (§11), template updates (§10).

---

## 5. Cross-cutting requirements

### 5.1 Privacy & deployment
Local-first, zero egress (T28 runs with network disabled). Escalation ladder: text+geometry+arithmetic → local OCR ×2 → logo/layout memory → local VLM or human → cloud LLM **off by default**.

### 5.2 Performance
CPU desktop. Full structural pass (all 26 batches, no OCR) in minutes; one worst-case batch (117 PDFs, 6 scans) end-to-end in ≲10 min on 8 cores. Parallelize per PDF (render+OCR dominate); one `ZipFile` handle per worker or bytes dispatched from the reader thread. Render once per page, cache, share.

### 5.3 Determinism, resumability, audit
Same inputs ⇒ same outputs (heuristic core). Artifacts persisted per `(batch, entity, pdf_sha256)`; resume never re-extracts finished work. Audit log is append-only JSONL.

### 5.4 Guardrails (each encodes a corpus-observed failure mode)
- Don't infer a value's type in comparison (the column defines it); don't pick the PDF value that equals Excel (assignment ≠ verdict — dates, amounts, Total/Amount-Due all); don't string-compare — typed domains only.
- Don't pre-normalize invoice ids before exact pairing (Olsen dot pair); don't pair on an *extracted* invoice number (circular); don't require the property prefix (19 legit failures); don't skip the longest-match tie-break (`84`/`186784`).
- Don't assert: one workbook/folder, name=folder, exact checksum, property homogeneity, fixed entities (all falsified — §3.3).
- Don't verify one row's amount against the grand total (aggregate the group); don't call a failed group-total a mismatch before the subset step (HGR); don't treat unprinted portions as discrepancies (10/101).
- Don't reject negatives (credit memo); don't validate date freshness (13-month-old + future both legit); don't trust "biggest number" before the type gate (bank accounts); don't auto-resolve single-glyph diffs; don't trust text layers without the coherence gate (garbled WSF); don't trust ungrounded values.
- Don't address rows by content (12 identical rows exist) — physical index only; don't save the `data_only` handle (kills formulas); don't drop rows on `Expense Account == 'Total'` alone.
- Don't verify vendor against the filename hint (`SummitFire` serves two vendors); don't ASCII-compare before Unicode folding (U+00AD).
- Don't emit a false match — degrade to couldn't-verify.

---

## 6. Milestone plan (with decision gates and definitions of done)

Each milestone: **(a)** ask the user its decision gates (§7) before coding, **(b)** record ADRs, **(c)** meet the definition of done = listed §13 tests green against `invoices/`.

| Milestone | Scope | Decision gates to ask | Definition of done |
|---|---|---|---|
| **M0 — Foundations & corpus harness** | Repo scaffolding; in-memory zip walker; ledger reader (union, header-by-name, Total-row drop, checksum-to-cent); corpus stats CLI that reproduces §3.1 | **D1** Excel, **D2** PDF text, **D3** rendering | T1–T5 |
| **M1 — Pairing & grouping** | Tiered suffix pairing, collision rules, groups + consistency gate, cross-batch duplicate store, pre-flight `PairingReport` (CLI/JSON) | — (uses M0 stack) | T6–T10, T27 (gate cases) |
| **M2 — Classification & extraction** | Coherence-gated routing; page render cache; Reader A tokens+coords; Reader B (two OCR engines) full-page + region-scoped; junk tagging | **D4** OCR engines, **D5** layout/tables, **D6** scan preprocessing | T11 |
| **M3 — Assignment, grounding, comparison (text-native path)** | Stage 3 signal fusion + joint assignment; Stage 4 grounding; Stage 5 typed comparison: amount ladder 1–3, date interpretation sets, invoice-# tiers, vendor soft-flag; Stage 6 triage + confidence (§8) | **D7** money/date parsing, **D8** fuzzy/semantic matching | T12–T14, T17–T24 (text-native scope) |
| **M4 — Scan/OCR verification path** | Two-engine fusion on scans + garbled PDFs; single-glyph escalation; portion localization on scanned splits | — (uses D4) | T15, T16; T11 re-run full |
| **M5 — Write-back, export, audit (headless end-to-end)** | Two-handle write-back by physical row index; per-workbook export incl. supplements; report; audit log; resumability; full-corpus headless run | — | T25, T26, T28 + full T1–T24 regression |
| **M6 — Review UI** | Pre-flight screen; group queue; split view + highlighting; evidence panel; decisions; scoped bulk approve | **D9** backend, **D10** UI/viewer, **D11** packaging | UI walkthrough of every §3.4 fixture; decisions land in audit log + write-back |
| **M7 — Memory, dataset, escalation** | Per-payee-code templates (§10) incl. `subset_billing`; dataset capture (§11); confidence calibration; optional logo matcher / local VLM tier | **D12** logo matching, **D13** VLM tier (both may be "none for now") | T23 alias-quieting; dataset records for every human decision; calibration report |

Suggested ticket granularity: one `.scratch/` feature per milestone, one issue per bullet.

---

## 7. Tech stack menu — the decision gates

Rules of engagement (normative): **each gate below is a question for the user, asked at the milestone that first needs it** (§6). Present the options (keep the full lists — they are the menu), lead with the bolded recommendation, note license implications, then record the answer as an ADR. Ratings `R/A/S` = Robustness / Accuracy / Speed (H/M/L), CPU unless noted. **AGPL/GPL bind on distribution; several model weights are non-commercial even where code is permissive.**

### D1 — Excel read/write (M0)

| Tool | License | R/A/S | Best for |
|---|---|---|---|
| `openpyxl` | MIT | H/H/M | **Recommended.** Read + write `.xlsx`, preserves formatting; supports the mandatory two-handle pattern (§9) |
| `pandas` | BSD-3 | H/H/M | Comparison-logic ergonomics only — never header parsing here (`None` headers) |
| `python-calamine` | MIT | M/H/H | Fastest reader (Rust); read-only — bulk ingest, write with openpyxl |
| `xlsxwriter` | BSD-2 | H/H/M | Write-only; cannot preserve → unusable for in-place correction |
| `pylightxl` / `pyexcelerate` | MIT/BSD | M/M/M–H | Minimal installs / fast bulk writes |
| `xlwings` | BSD-3 | M/H/L | Only with a real Excel install; not headless |

### D2 — PDF text extraction (M0)

| Tool | License | R/A/S | Best for |
|---|---|---|---|
| `pdfplumber` (on `pdfminer.six`) | MIT | H/H/M | **Recommended.** Per-char/word boxes + table detection, permissive |
| `pypdfium2` | Apache/BSD | H/M/H | **Fastest permissive** text/coords (validated: parses all 1,266 corpus PDFs, zero errors) — good speed path alongside pdfplumber |
| `PyMuPDF` (`fitz`) | AGPL/paid | H/H/H | Fastest all-round; **AGPL** — internal use or paid license only |
| `pdfminer.six` | MIT | H/H/L | Most granular; slowest |
| `pypdf` | BSD-3 | M/M/M | Simple text + split/merge utilities |
| `pikepdf` | MPL-2.0 | H/–/H | Repair/decrypt preprocessing |

### D3 — PDF → image rendering (M0)

| Tool | License | R/A/S | Best for |
|---|---|---|---|
| `pypdfium2` | Apache/BSD | H/H/H | **Recommended.** PDFium; fast, permissive |
| `PyMuPDF` | AGPL/paid | H/H/H | **AGPL** |
| `pdf2image` (+ poppler) | MIT (+ **GPL**) | H/H/M | Poppler is GPL — avoid if distributing |
| Ghostscript | AGPL/paid | H/H/M | **AGPL** |
| `Wand` (ImageMagick) | MIT | M/H/L | Heavier |

### D4 — OCR engines, primary + independent second reader (M2)

| Tool | License | R/A/S | Best for |
|---|---|---|---|
| `RapidOCR` | Apache-2.0 | H/H/H | **Recommended primary.** PP-OCR ONNX, light CPU, boxes + per-line confidence. Measured on this corpus: scan line items ≥0.998, invoice #s 0.999, Rubicon wordmark 0.995 |
| Tesseract / `pytesseract` | Apache-2.0 | H/M/H | **Recommended second reader** — different architecture ⇒ genuinely uncorrelated errors |
| PaddleOCR (PP-OCRv4/v5) | Apache-2.0 | H/H/M | Strongest classic engine; heavier install |
| docTR | Apache-2.0 | M/H/M | Strong on receipts/forms; GPU-leaning |
| EasyOCR | Apache-2.0 | M/H/L | 80+ languages; ~3× slower CPU |
| Kraken / MMOCR / TrOCR / keras-ocr | Apache/MIT | M/H/L | Niche or GPU-bound |

### D5 — Layout & table structure (M2)

| Tool | License | Best for |
|---|---|---|
| PaddleOCR **PP-StructureV3** | Apache-2.0 | **Recommended.** Layout + table cells with row/col intact (drives the summand/rate distinction and HGR line items) |
| Docling | MIT | Clean hierarchical `DoclingDocument` |
| `unstructured` | Apache-2.0 | Semantic element labeling |
| deepdoctection / LayoutParser | Apache-2.0 | Orchestration / classic building blocks |
| Marker | code GPL | PDF→MD; split license |
| LayoutLMv3 / Donut (fine-tune) | **non-commercial weights** | Tier-2 upgrade on your own dataset (§11) |

### D6 — Scan preprocessing (M2; conditional path only)

`opencv-python` (Apache-2.0) — **recommended**: deskew/denoise/binarize · `scikit-image` · `deskew` · `Pillow` · `imutils`. (Corpus scans OCR ≥0.998 untouched; this is a low-stakes gate — fine to take the default.)

### D7 — Money & date parsing (M3)

Money: `decimal` (stdlib — **required**, never float) · `Babel` (**recommended**, locale-aware `1.650,00`) · `price-parser` · `py-moneyed`.
Dates: `python-dateutil` (**recommended**; interpretation sets via `dayfirst`) · `dateparser` (**recommended companion** for messy formats) · `ciso8601` (ISO fast path) · `arrow`/`pendulum` · `datefinder`. Must cover the nine A.1 format families.

### D8 — String/fuzzy/semantic matching (M3)

`RapidFuzz` (MIT — **recommended**; unlike GPL `thefuzz`) · `jellyfish` (phonetic, vendor variants) · `sentence-transformers` (MiniLM-class, novel label phrasings — optional, adds a model download) · `textdistance` · `difflib` (stdlib baseline). Unicode folding: `unicodedata` NFKC + a ten-line dash-class table (no dependency).

### D9 — Backend service (M6)

`FastAPI` (MIT) — **recommended** · `Flask` / `Django` (BSD-3) · `Streamlit`/`Gradio` server-side (if D10 chooses them).

### D10 — Review UI & PDF viewer (M6)

| Option | Trade-off |
|---|---|
| React + Mozilla `PDF.js` (+ `react-pdf`) | **Recommended.** Full control: canvas-overlay highlights from PDF-space coords, split view, keyboard flow |
| `Streamlit` / `Gradio` | Fastest internal MVP; limited split-view/highlight control |

### D11 — Desktop packaging (M6; optional)

`Tauri` (MIT/Apache) — **recommended if packaging** · Electron (heavier) · none (serve locally).

### D12 — Logo / vendor image matching (M7; optional)

**OCR-first is the recommended default** (wordmarks read as text — 0.995 measured; no extra dependency). For graphic-only marks: `imagehash` (BSD-2, per-payee-code cache) → OpenCV ORB/SIFT → OpenCLIP / DINOv2 (GPU upgrade) → FAISS at scale.

### D13 — VLM escalation tier (M7; optional, default **none**)

Only if the residual flagged-case rate justifies it; always grounded + human-confirmed: Qwen2.5-VL 3B/7B (Apache-2.0, native boxes — **first to benchmark**) · PaddleOCR-VL-0.9B · Granite-Docling-258M · Moondream2 (<2B, CPU-capable) · MiniCPM-V 2.6 / DeepSeek-OCR / olmOCR-2 / GOT-OCR2.0 (verify weights). ⚠️ Surya weights are Rail-M (revenue caps); LayoutLMv3/Donut weights non-commercial.

**Reference build (all defaults; CPU, permissive):** `openpyxl` + `pdfplumber` + `pypdfium2` + `RapidOCR`/Tesseract + PP-StructureV3 + `opencv` (conditional) + `decimal`/`Babel` + `dateutil`/`dateparser` + `RapidFuzz`/`jellyfish` + `FastAPI` + React/`PDF.js`. Comfortably handles the measured volume with no GPU.

> The OCR/doc-parsing space moves quickly and licenses shift. Treat every list as a starting shortlist; benchmark the top 2–3 on **these invoices** using *grounded field accuracy* (§11 makes the benchmark automatic), and re-verify licenses—especially model weights—against your distribution model.

---

## 8. Confidence model (fusing independent readers)

**Two independent readers per region:** digital ⇒ native + region-scoped OCR; scan/garbled ⇒ OCR-A + OCR-B (different architectures). **Alignment:** OCR pixel boxes → PDF space (×72/DPI); align overlapping native/OCR tokens by minimizing `1 − (α·IoU + β·string_similarity)`; fused tokens carry `{native_str?, ocr_str?, ocr_conf?, agree}`.

**Reconciliation:** agree ⇒ use native string, mark *corroborated*. Disagree ⇒ native wins on digital **unless** the layer is flagged corrupt (coherence gate — the garbled WSF case), OCR wins on scans; a disagreeing char in a numeric field ⇒ single-glyph human check. One-source-only (logo caught by OCR, absent natively — Rubicon) ⇒ usable, lower support.

**Confidence — computed before Excel enters** (independence is what makes a later mismatch trustworthy). Hard gates first: ungrounded ⇒ couldn't-verify; unparseable ⇒ flag. Then a graded score over: source fidelity, cross-source agreement, OCR token confidence, assignment certainty (label+arithmetic > pure spatial), format validity (deep invoice-# tier and month-only dates score low), arithmetic consistency (ladder step 1 > 2). Combine as a conservative product-with-floor, or a calibrated learned score once §11 data exists. Bands: **≥0.90 verified · 0.60–0.90 light review · <0.60 couldn't-verify.** Verdict (match/mismatch) is orthogonal to confidence.

*Worked examples.* **Rubicon `INV-RU20497`:** total 375.00 native+OCR agree, grounded, labeled `AMOUNT DUE`; chain reconciles (`225+150=375`; the $75s are unit *rates*, excluded by table-column role; `Subtotal 375 + Tax 0 − Payments 0 = Due 375`); unlabeled date `6/19/2026` assigned by co-location under the invoice #, `Due Date 7/19/2026` rejected by anti-label ⇒ verified. **HGR `109680` (subset):** 7 rows × 595 = 4,165 ≠ assigned total 7,140 (labeled + line-sum arithmetic) ⇒ **verified mismatch** at the printed total, extracted value $7,140.00, with "pays 7 of 12 lines: 4,165.00 of 7,140.00" riding along as the explanation and the paid lines grounded (v7, ADR 0019 — subset shapes are presumptive keying errors; never auto-verified, and with a confident assignment, confidently accused).

---

## 9. Zip streaming & write-back mechanics

**Read everything from the zips in memory** — `openpyxl`, `pdfplumber`, `pypdfium2` all accept bytes/`BytesIO`; OCR runs on rendered images. Stream one member at a time, release before the next. One `ZipFile` handle is not thread-safe: dispatch bytes to workers or open a handle per worker. Parallelize at the PDF level.

```python
def iter_batch(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        for entity, files in group_by_folder(zf.namelist()).items():
            ledgers = [
                (name, openpyxl.load_workbook(io.BytesIO(zf.read(name)),
                                              read_only=True, data_only=True))
                for name in files["xlsx"]          # UNION: primary + any "(2)" supplement
            ]
            for pdf_name in files["pdfs"]:
                pdf_bytes = zf.read(pdf_name)      # text via pdfplumber; render via pdfium
                ...
                del pdf_bytes
```

**Write-back — the two-handle pattern (mandatory).** The read handle (`data_only=True`) replaced formulas with cached values *in that object*; saving it would destroy the Total `=SUM` (and `read_only` objects can't save). Corrections go through a fresh handle per workbook — supplements written back to their own filenames:

```python
def write_corrections(xlsx_bytes, corrections, out_path):
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))   # no read_only / data_only
    ws = wb["Sheet1"]
    for c in corrections:                 # c.row = PHYSICAL index (duplicate rows exist)
        cell = ws.cell(row=c.row, column=c.col)
        assert cell.value == c.old        # drift guard
        cell.value = c.new                # typed: Decimal→float, date→datetime
        cell.fill = CHANGED_FILL          # + comment: old → new, who, when
    wb.save(out_path)                     # title, I/O/P, formats, =SUM all survive
```

Edit cells in place — never rebuild from a DataFrame. After Amount corrections, re-run the cent-level checksum against the new expected Σ. Only final outputs are written to disk (corrected workbooks mirroring input layout, report, audit log, dataset).

---

## 10. Per-vendor template memory

**Key: `Payee Code`** (stripped). 172 codes; no vendor string maps to two codes; codes survive renames. One JSON per code:

```json
{
  "payee_code": "hod001",
  "vendor_ledger_names": ["Hodgdon Group Realty, Inc."],
  "aliases": ["Hodgdon Group Realty", "HGR"],
  "logo_hashes": ["phash:9f3c…"],
  "fields": {
    "invoice_number": {"regex": "^\\d{6}$", "label_aliases": ["Invoice #"],
                       "region": {"page": "first", "bbox": [40, 30, 300, 120]}, "reading": "label-above"},
    "invoice_date":   {"formats": ["M/D/YYYY"], "label_aliases": ["Date"]},
    "total":          {"label_aliases": ["Total"], "arithmetic": "itemized",
                       "region": {"page": "last", "bbox": [700, 850, 980, 950]}}
  },
  "billing_behavior": {"subset_billing": true, "line_item_property_tokens": true,
                       "recurring_amounts": ["595.00/property/month"], "issues_credit_memos": true},
  "layout_variants": 1,
  "stats": {"invoices_seen": 87, "locator_hit_rate": 0.95, "last_updated": "2026-07-11", "version": 9}
}
```

**Update** from every human-verified invoice: grounded locations (decaying running distribution; trust after ≥N consistent hits), label/vendor aliases (absorbing PDF trade/legal splits *and* ledger renames), formats, billing behavior. Multiple layout variants when observations cluster. Versioned + audited. **Apply as priors, never overrides** — bias region search, prime labels/formats, select the expected ladder step; live-document evidence always decides; stale locators decay and re-learn.

**Economics (measured):** 52/172 codes are single-batch (cold-start is permanent for ~30% — corroboration signals must carry them); the recurring 120 concentrate volume (`div001` 22/26 batches, `hod001` 87 PDFs, `ind002` 17, `adv006` 15, `eld001` 14) — memory pays for itself immediately.

---

## 11. Training dataset capture

Every human-verified invoice persists as a labeled example (LayoutLM-style token labels **and** Donut/GOT-style canonical JSON):

```
dataset/
  images/{uid}_p{n}.png     ocr/{uid}.json        # tokens {text,bbox,conf,source,page}
  annotations/{uid}.json    targets/{uid}.json    # field labels / canonical JSON
  manifest.jsonl  schema.md  README.md
```

Annotation core: `uid` = PDF sha256; `payee_code`, `entity`, `batch_date`, `source_kind: digital|scan|garbled`; per-field `{value, raw, type, page, bbox, token_ids, label_source, verified}`; `line_items[]` (with `property_token` where printed); `excel_link {invoice_no, amount_group_sum, ladder_step, rows}`; **`correction {pre, post}`** (training signal + live error-rate + active-learning priority); `pipeline_version`, timestamp.

Rules: gold = human-verified, silver = auto-extracted (flagged); bbox 0–1000 + page size, token/label shape aligned to SROIE/CORD/FUNSD; **split by payee code** (the 52 single-batch codes are a natural unseen-vendor test pool); append-only; on-prem always (real bank data in-corpus), redact if ever exported.

Each human correction updates three things at once: the corrected Excel, the vendor template (§10), and this dataset (which also calibrates §8's confidence).

---

## 12. Validation record

**Confirmed on all 26 batches (programmatic):** identical workbook layout 132/132; typed dates 1,603/1,603; compound Total-row condition unique in every workbook; tiered pairing 1,266/1,266 with zero unresolved ambiguity; vendor/payee/date group homogeneity 1,266/1,266; group Σ printed in 99.2% of text-native (all exceptions explained); checksum-to-cent 132/132; no vendor string spans two payee codes; no cross-batch (payee, invoice #) recurrence; all 1,266 PDFs parse.

**Falsified (§3.3)** — encoded as guardrails and tests; do not re-assume.

**Open questions for the AP team:**
1. Multi-invoice-per-PDF — never observed (1,266 = 1,266); confirm impossible, else Stage 0 needs page splitting.
2. True partial payments (`Total ≠ Amount Due` on a single-entity invoice) — subset billing and one credit memo are observed; a partial-payment chain is not. The flag rule stays.
3. Supplemental `(2).xlsx` semantics — observed once; v4 assumes separate write-back per workbook. Confirm intended workflow.
4. The Olsen `26-1220`/`26-1220.` convention — confirm the trailing-dot disambiguation is deliberate AP practice (the spec treats it as such).
5. The two garbled WSF PDFs — confirm OCR-based verification is acceptable evidence for them.
6. Retention/access — batches, renders, dataset, audit log.

---

## 13. Acceptance test suite

Exact counts for this corpus; run against `invoices/` in place. Milestone mapping in §6.

| # | Test | Expected result |
|---|---|---|
| T1 | Ingest all 26 zips | 129 folders, 132 workbooks, 1,603 rows, 1,266 PDFs; entities {AFI, AGR, ARE, SLF, SWF, KWF} parsed from folder names |
| T2 | Multi-workbook folders | `04102026` AGR/SLF/SWF: 2 workbooks each, disjoint rows; folder ledger = union; the 16 supplemental rows pair to their 16 PDFs |
| T3 | Header parse | Columns by name incl. `None` at I/O/P, all 132 workbooks; Total row excluded only by the compound condition |
| T4 | Checksum | 132/132 balance to the cent; exact-Decimal comparison fails on exactly 22 primary workbooks (drift ≤ 1.5×10⁻¹¹) — tolerance is load-bearing |
| T5 | Naming tolerance | `04212026` ingests despite `04262026*.xlsx` inside `04212026*` folders — warning, not failure |
| T6 | Pairing | 1,266/1,266 unique; `…3QTR 26 030.pdf`→`3QTR 26 030`; `201418BayCityW332200.pdf`→`W332200` not `332200`; `.PDF` uppercase paired; `…Vortex47 - 2250408.pdf`→`47 - 2250408` |
| T7 | Pairing tiers & the dot pair | Exact tier pairs 1,265; `agrutslsGlassMasters45545.pdf`→ledger `45545.` at the trailing-punct tier (tier recorded). **Olsen pair:** `…26-1220.pdf`→`26-1220`, `…26-1220..pdf`→`26-1220.`, both at the exact tier, no ambiguity; each group verifies against its own amount (1,432.75 / 1,998.50) — a pre-normalizing implementation fails this test |
| T8 | Suffix collision | `06022026` ARE: `…186784.pdf`→`186784` (longest+prefix), `…84.pdf`→`84`; no ambiguity error |
| T9 | Prefix demotion | All 19 prefix-mismatched pairings (e.g. `aficar2wAdvancoFire41811-1.pdf` vs property `aficar3w`) pair with a low-severity warning |
| T10 | Grouping | `WSF782848`→4 rows Σ 2,870; `100402284890`→12 duplicate-content rows as ONE group; HGR `109701`→41 rows Σ 24,395 across 41 properties with no homogeneity failure; vendor/payee/date homogeneity 1,266/1,266 |
| T11 | Route classification | Exactly 58 image-only; garbled `WSF774548`/`WSF777560` (clean-ratio ≤ 0.36, 0 vocab hits) route to OCR; Camelback (~350 chars) stays digital; 62 junk-marker PDFs flagged without route downgrade |
| T12 | Amount ladder step 1 | Group Σ found in 1,198/1,208 text-native; Otis `1,469.00+152.77=1,621.77`; Rubicon chain to 375.00 |
| T13 | Ladder step 2 (subset) | HGR `109680`: 7 rows ↔ 7 of 12 lines (property tokens match after prefix drop), "4,165.00 of 7,140.00", verified at line level; `109701`: 41/41; all 8 subset cases resolve, none reported as mismatch |
| T14 | Credit memo | `109678` (−6,225.18) pairs to `201685HGR109678.pdf`, parses, groups, renders as credit — no crash, no sign-related false mismatch |
| T15 | Scanned splits via OCR | `WSF782841`: 170.00 & 600.00 + total 770.00 located; `WSF782848`: all four portions + 2,870.00 (conf ≥ 0.99) |
| T16 | Portion softness | The 10 text-native split groups printing no portions (incl. the 12-row elevator group) are NOT discrepancies — group-level check is authority |
| T17 | Invoice-# tiers | `214410‑1` (U+00AD) matches at Unicode tier; `41818-1`↔printed `41818` at `-N` tier; `72406228(2)`↔`72406228` at `(N)` tier; `45545.`↔`45545` at punct tier; every tier recorded and surfaced |
| T18 | Date parsing | `24-Jun-2026`; ISO `2026-06-03`; `04-30-26`; `5-1-26`; `Apr 02, 2026` (labeled `Issued`); `June 2026` → month-level match with capped confidence; Camelback future date verifies without warning |
| T19 | Real date mismatches surface | Vortex `47 - 2250408`: printed `4/13/2026` vs ledger 2026-04-20 → verified mismatch, grounded; Tiger `196`: printed `5/26/2028` vs ledger 2026-05-28 → mismatch (never silently resolved toward Excel) |
| T20 | Date anti-labels | Rubicon unlabeled date assigned by co-location, `Due Date +30d` rejected; WSF `04-30-26`/`05-30-26` due-date decoy rejected; Olsen service-period range never the invoice date |
| T21 | Decoy rejection | NationsRoof bank `7528973269`/routing `021407912`; HGR wire block (routing `122042807`, acct `08291000`, ×87 PDFs); ZIP+4 — never candidates for amount or invoice # |
| T22 | Logo vendor | Rubicon vendor produced by OCR from the wordmark (absent from text layer), grounded, conf ≥ 0.99 |
| T23 | Vendor soft-flag & rename | `Wendt` vs printed *Hidden Eye*: informational flag once, silent after alias confirm; `div001` ledger rename creates no new identity |
| T24 | Identical-amount distinct invoices | Blue Air `500006207`/`500006208` (both 1,330.00) and HGR's repeated 595.00/4,165.00 verify independently with per-file grounding |
| T25 | Write-back round-trip | Correct one Amount (by physical row index) → title row, I/O/P byte-identical, formats, live `=SUM` all survive; cell highlighted + commented; `(2).xlsx` written back as its own file |
| T26 | Blindness property | Corrupt one Excel Amount in a fixture copy → extraction output bit-identical; verified mismatch reported with the true printed value |
| T27 | Hard gates | Remove a PDF → group unpaired pre-flight and surfaced, *every other group still verifies (v8, ADR 0020 — was "nothing downstream runs")*; alien PDF → orphan, listed; duplicated (payee, invoice #) across batches → duplicate flag |
| T28 | No egress | Full 26-batch headless run with network disabled; only the outputs directory written |

---

## Appendix A — Observed corpus inventories (feed the parsers & gazetteers)

**A.1 Date formats (all must parse):**

| Format | Example | Source |
|---|---|---|
| `M/D/YYYY` | `7/1/2026`, `6/19/2026` | Camelback, Rubicon, IES, HGR |
| `MM/DD/YYYY` | `08/14/2026` | State of California |
| `Month D, YYYY` | `June 23, 2026` | Advanco |
| `Mon D, YYYY` (abbrev.; often labeled `Issued`) | `Apr 02, 2026` | CMAX, Gunthers |
| `DD-Mon-YYYY` | `24-Jun-2026` | Collins |
| `YYYY-MM-DD` | `2026-06-03` | Preferred Plumbing |
| `MM-DD-YY` | `04-30-26` | Western States Fire, RCM |
| `M-D-YY` | `5-1-26` | Silverstate Locksmith |
| `Month YYYY` (no day → month-level match) | `June 2026` | Lawn Enforcement |

Anti-target shapes: service-period ranges (`Jan 26th-Feb 25th 2026`), signature dates, boilerplate dates (surcharge notices).

**A.2 Date labels:**

| Positive (priority order) | Anti-labels (never the invoice date) |
|---|---|
| `Invoice Date` | `Due Date` / `Invoice Due Date` / `DUE:` (~+30 d — the most dangerous decoy; WSF prints the pair `04-30-26`/`05-30-26`) |
| `Billed date`, `Issued` | `Service Date`, `Completed Date` |
| `DATE:` / bare `Date` | `Billing Date`, `Inspect Date`, signature dates |
| *(unlabeled → co-location with anchored invoice #: Rubicon, HGR)* | line-item / service-period dates inside the table region |

**A.3 Invoice-# labels and decoys:**

| Positive | Decoys on the same pages |
|---|---|
| `Invoice #` / `Invoice #:` / `INVOICE #` | `CUSTOMER REF. NBR.`, `Customer #`, `Customer Order No.`, `Customer No.` |
| `Invoice Number` / `Invoice Nbr` | `PO NUMBER`, `P.O. Number`, `Customer PO`, `WO #`, `AFE #` |
| `Reference No.:` (IS the invoice # for Collins) | `CL #:`, `Lic:`, `Contractor Lic. #`, `Broker Lic` (HGR) |
| bare `INVOICE 53259` / `Invoice 72406228` | `Bank Account Number`, `Routing #`/`Accounting #` (HGR wire block), `Tax ID` |
| inline `#INV-RU20497` | ZIP+4, phones, serial/model numbers, `Conveyance Nbr` |

**A.4 Amount labels:** `Amount Due` (preferred target) · `Balance Due:` · `Total` · `Total Invoice:` · `TOTAL AMOUNT` · `TOTAL DUE` · `Subtotal` (summand, never target) · `Payments to Date` (modifier) · surcharge-notice percentages/amounts (boilerplate decoys).

**A.5 Vendor identity cases (keyed by `Payee Code`):**

| Code | Ledger `Vendor` | Printed on PDF | Case |
|---|---|---|---|
| `div001` | `Divisions Inc. dba` → `Divisions Maintenance Group` | `Divisions Inc.`; DMG letterhead | **ledger rename** + dangling dba + hint mismatch |
| `wes008` | `Bosch building tech LLC DBA West Coast…` / `Climatec AKA West Coast…` | West Coast Fire branding | ledger rename, `AKA` |
| `ind002` | `Famand, Inc dba` (dangling) | `Famand Inc. dba Indoor Environmental Services` | code encodes trade name |
| `hes001` | `Wendt Enterprises, Inc.` | *Hidden Eye* only | fuzzy ≈ 0 on a correct invoice |
| `cam002` | `Camelback Landscape & Maintenance` | `THOMAS A. KIRKEGAARD ENTERPRISES, INC. DBA CAMELBACK…` | reverse direction |
| `rub002` | `Rubicon Contracting, LLC` | wordmark logo only | OCR-from-logo (0.995) |
| `hod001` | `Hodgdon Group Realty, Inc.` | `Hodgdon Group Realty Inc.`; `HGR` hint | subset billing, multi-property, credit memo, wire-block decoys |
| `sum002`/`sum004` | Summit Fire Protection / Summit Fire & Security | both hinted `SummitFire` | one hint, two vendors |
| `gra001`/`gra002` | Graves 7 / Graves 6 | both print "Preferred Plumbing…" | near-duplicates, distinct codes |
| 8 codes | dangling `dba`/`aka` (`Gabriel Sanchez dba`, `Verde Property Services dba`, `Mariani Enterprises LLC dba`, `Certified HVAC Incorporated dba`, …) | trade names | strip dangling connectors before fuzzy |

**A.6 Invoice-# shapes (ledger side):** numeric short (`84`, `1435`) · numeric long (`2600534909`, `100402284890`) · leading zeros (`00036063`, `011982`) · alpha prefix (`W332200`, `WSF782841`, `RCM2357626-05`, `SR000112416`, `DFS082294`) · hyphenated (`INV-RU20497`, `26-43070`, `0064883-CA`, `565-059260309002`) · internal spaces (`E 2295181 SA`, `3QTR 26 030`, `47 - 2250408`, `1909 0426`) · trailing punctuation (`45545.`, `26-1220.` — the latter deliberately distinguishing a same-numbered pair) · AP dedupe `(N)` (`72406228(2)`) · `-N` sometimes printed (`214410-1`) sometimes not (`41818-1`) · Unicode dash in print (U+00AD).

**A.7 Layout/reading directions:** label-left · label-above column pairs (`Date  Invoice #` over values — Hidden Eye, HGR) · unlabeled/co-located (Rubicon) · totals chain bottom-right · property-token + amount line items (HGR) · remit-to / `c/o` blocks naming a *different* company than the vendor (Collins c/o Universal Funding; tenant invoices `c/o Hodgdon Group Realty`) — never the vendor without corroboration · boilerplate decoy blocks (wire instructions, surcharge notices, lien-release legalese).
