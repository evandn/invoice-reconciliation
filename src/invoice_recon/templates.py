"""§10 — per-vendor template memory, keyed by stripped Payee Code.

One JSON per code. Applied as **priors, never overrides**: template aliases
extend (never replace) the ledger alias set; ``subset_billing`` quiets the
"pays N of M lines" soft flag after a human has seen it once. Versioned —
every update bumps ``version`` and stamps ``last_updated``.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from .fsatomic import atomic_write_text
from .vendor import alias_variants


@dataclass
class VendorTemplate:
    payee_code: str
    vendor_ledger_names: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)  # human-confirmed PDF strings
    subset_billing: bool = False
    # Human approved an AP-decoration invoice-# tier (trailing punct, (N),
    # -N) for this code — subsequent deep-tier matches verify silently.
    accepts_deep_id_tiers: bool = False
    invoices_seen: int = 0
    last_updated: str = ""
    version: int = 0


class TemplateStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, payee_code: str) -> Path:
        return self.root / f"{payee_code.strip()}.json"

    def load(self, payee_code: str) -> VendorTemplate:
        path = self._path(payee_code)
        if not path.exists():
            return VendorTemplate(payee_code=payee_code.strip())
        raw = json.loads(path.read_text(encoding="utf-8"))
        return VendorTemplate(**raw)

    def _save(self, template: VendorTemplate) -> None:
        template.version += 1
        template.last_updated = dt.date.today().isoformat()
        atomic_write_text(
            self._path(template.payee_code), json.dumps(template.__dict__, indent=1)
        )

    def record_verified(
        self,
        payee_code: str,
        *,
        vendor_ledger_name: str | None = None,
        subset_billing: bool = False,
    ) -> None:
        """Learn from one verified invoice (auto tier — no override power)."""
        template = self.load(payee_code)
        template.invoices_seen += 1
        if vendor_ledger_name and vendor_ledger_name not in template.vendor_ledger_names:
            template.vendor_ledger_names.append(vendor_ledger_name)
        if subset_billing:
            template.subset_billing = True
        self._save(template)

    def confirm_alias(self, payee_code: str, printed_name: str) -> None:
        """A human confirmed a printed vendor string for this code (T23)."""
        template = self.load(payee_code)
        if printed_name not in template.aliases:
            template.aliases.append(printed_name)
        self._save(template)

    def confirm_deep_id_tier(self, payee_code: str) -> None:
        """A human approved an AP-decoration invoice-# match for this code."""
        template = self.load(payee_code)
        if not template.accepts_deep_id_tiers:
            template.accepts_deep_id_tiers = True
            self._save(template)

    def aliases_for(self, payee_code: str) -> frozenset[str]:
        template = self.load(payee_code)
        out: set[str] = set()
        for name in template.aliases + template.vendor_ledger_names:
            out |= alias_variants(name)
        return frozenset(out)
