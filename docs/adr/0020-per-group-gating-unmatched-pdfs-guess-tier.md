# 0020 — Per-record gating, unmatched PDFs in the UI, guessed-PDF pairing

Date: 2026-12-20
Status: accepted

## Context

A batch was reported as "doesn't work". One of its entity folders stopped at
pre-flight. Spec §4 Stage 0.6's blocking gate halted the whole folder, and the
review app showed "pending" forever under a red wall of text. Two separate
problems were behind it:

- **Letter prefix dropped from the file name.** Several records of one vendor
  are keyed like `IN50410`, but their PDFs are named like `…Acme50410.pdf`,
  without the `IN`. The PDFs print `IN50410` as their invoice number. Suffix
  pairing (ADR 0014) correctly refuses these, so those records had no PDF and
  those PDFs had no record.
- **PDFs with no ledger row.** They sit in control-number gaps in the ledger,
  so they were probably never keyed.

A few bad files blocked every good record, and the accountant could neither
open the stray PDFs nor see which records lacked one. The corpus had been clean
(spec: "a future hit is a real problem for a human"); this batch was that hit.

## Decisions

1. **Gate per record, not per folder.** A group is *verifiable* when it has
   exactly one PDF and its rows agree on vendor, payee code and date
   (`GroupPairing.verifiable`). Verifiable groups always verify. Everything else
   is surfaced where it occurs. Nothing stops the folder: `PairingReport.blocking`
   is now `needs_attention`, which flags but does not halt. Checksum failures,
   ambiguous pairings and heterogeneous groups stay listed as hard failures.
   Records matched by more than one PDF are hard failures too, but the report
   also carries them structured (`PairingReport.multi_pdf_groups`), so the UI
   can list their PDFs.
   **Everything that needs a manual check sits in one amber folder notice**,
   one section per problem: "N PDFs have no matching record in the ledger:",
   "Record X matches more than one PDF:" (its PDFs follow, one per line, each
   openable), then any other hard failure as a plain line.
2. **Unmatched PDFs are listed and openable.** The amber folder notice names
   each PDF with no ledger record, one per line. Clicking one opens it in the viewer with
   no highlights and no extra header. The deep link is `?p=<zip member>`,
   valid only for a PDF one of the folder notices lists. The file
   list shows an amber badge with the count. Supplemental OCR is warmed for
   unmatched PDFs after the folder's records are verified (ADR 0016). Each
   warm-up is wrapped in its own try/except, so a bad stray file can never
   fail the batch. The viewer still OCRs on demand if the warm-up didn't run.
3. **A record without a PDF gets its own line**, in red: "No matching PDF". It replaces the folder-level "no PDF for invoice …" text. Selecting
   that record shows the unmatched PDFs as candidates ("could it be one of
   these?"). A record claimed by several PDFs says "Several PDFs match this
   record" instead, and selecting it lists those PDFs, each openable.
4. **Tier 3 — guess, by content.** File names stay the first and main match
   (tiers 1–2): they paired every corpus record, and they keep the Number check
   independent — choosing a PDF by the number it prints would make that check
   pass by construction. Tier 3 runs only between records and PDFs that tiers
   1–2 left unmatched on *both* sides (`contentpair.py`). A leftover record and
   a leftover PDF pair when verifying them together shows all of:
   - the PDF prints the record's **full** invoice number, at an
     invoice-number tier that keeps its letters (`exact`, `unicode`, `case`,
     `separator`; not `prefix` or `leading-zero`) — `confirms_full_id`;
   - the **amount or the vendor** agrees too (an id alone could be a mention);
   - **one-to-one**: no other leftover PDF passes for the record, and no other
     leftover record passes for the PDF;
   - the id has at least 4 characters (`92` prints in addresses and quantities).

   The tier is recorded as `guess`. This covers the dropped letter prefix
   (`IN50410` → `…Acme50410.pdf`), typos and files swapped between two
   leftover records — each pairs with the record it prints. It replaces a first
   version of tier 3 that paired by the file name's digits alone.
   Finding the pairs reads PDFs, so it runs in the background job and the
   headless run (at most 400 record × PDF checks per folder; an unreadable PDF
   pairs with nothing), and is stored per folder in
   `artifacts/<batch>/<entity>/content-pairs.json` under a fingerprint of the
   leftovers. `pair_folder(ledger, content_pairs)` applies it; the review views
   read the stored result, so until the job finishes a folder shows its
   leftovers as unmatched. The `invoice-recon preflight` CLI reads no PDFs and
   shows file-name tiers only. Stored results are reused only for the record
   they were verified for, so a PDF that moves to another record re-verifies.
5. **A guess stays answerable to the document.** The result carries
   `evidence.pairing_tier = "guess"` and `evidence.guess_confirmed`. Should
   verification ever stop confirming the full id, the triage is demoted from
   verified to couldn't-verify and the line turns red.
6. **Wording and colors** (chosen by the user), one line under the record:
   - green — `Guessed PDF: <file>` (the normal case: content confirmed it)
   - red — `Guessed PDF: <file>` (verification no longer confirms it)
   - red — `No matching PDF`
   - red — `Several PDFs match this record`
   - red — `PDF probably belongs to record <id>`: a file-name pairing whose PDF
     doesn't print its own number but prints, under an invoice label, the full
     number of exactly one other record in the folder — two files may be
     swapped. A hint only: nothing is re-paired.

   The tooltip explains each line. The folder notice stays amber: it is a
   to-do list, not an error. Key facts (number, date, amount, vendor) are *not*
   shown beside unmatched PDFs — they would crowd the notice.
7. **Headless report** rows: `UNMATCHED-PDF` per stray PDF; `NO-PDF`,
   `MULTIPLE-PDFS` or `NOT-VERIFIED` per non-verifiable record; and `PREFLIGHT`
   per hard failure. `RunSummary.blocked_folders` is replaced by `unmatched_pdfs`
   and `unpaired_groups`. The CLI exits 1 when any of these, or a duplicate flag,
   is present.

## Why this is safe

- **Tier 3 cannot steal or reshuffle a file-name pairing.** It only sees what
  tiers 1–2 left on both sides; a stale stored pair whose record or PDF has
  since matched by file name is ignored. Across the 16 corpus batches
  available when this was built (80 folders), no folder had leftovers on both
  sides, so tier 3 had nothing to do and every folder was still "ok".
- **It needs two independent agreements.** The full id printed *and* the
  amount or vendor, one-to-one — a PDF that merely mentions another invoice
  number doesn't pair.
- **Swaps show up either way.** Files swapped between two leftover records
  pair with the records they print; files swapped while keeping valid names
  pair by file name, fail the Number check, and each record gets the
  "PDF probably belongs to" hint naming the other.

## Consequences

- Spec §4 Stage 0.4 gains tier 3, and Stage 0.6 is no longer blocking. §4
  Stage 7's "blocking pre-flight screen" and T27's "nothing downstream runs"
  are amended accordingly. T27 now asserts that only the affected record is
  surfaced.
- ADR 0014's "Pairing is Invoice-#-suffix only" still holds for tiers 1–2.
  Tier 3 is the one, narrowly fenced, exception: it pairs only what file names
  leave, and only on what the PDF itself confirms.
- New tests: `tests/test_m1_guess_pairing.py` (pairing rules, with verification
  faked) and
  `tests/test_m5_unmatched_integration.py` (headless + API, on doctored copies
  of the synthetic demo batch).
