# 02 — Wire Babel/dateutil/dateparser as the messy-format fallback tier

Status: needs-triage
Milestone: M7 — from M0–M5 code review (ADR 0007 implementation note)

The gate chose decimal+Babel and dateutil+dateparser; the nine §A.1 families
are hand-rolled for reading-set semantics and the libraries are currently
unused. Wire them *behind* the family parsers (only when families fail;
strict settings; reading-set semantics preserved) so novel formats degrade
gracefully. Re-measure corpus counts after wiring — new accepted strings can
shift candidate sets.

## Comments
