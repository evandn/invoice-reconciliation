# 02 — Invoice groups + consistency gate

Status: resolved
Milestone: M1

Group rows sharing a raw `Invoice #` across the folder's workbooks (spec §4
Stage 0.5). Expected total = Σ(amounts), may be negative. Consistency gate:
homogeneous in Vendor, Payee Code, Invoice Date; `Property` may vary
(multi-property invoices). Heterogeneity ⇒ surface, don't merge.

Definition of done: T10.

## Comments
