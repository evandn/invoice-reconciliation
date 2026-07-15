"""Layout registry and page assembly.

Twenty distinct layouts (`layouts_a` 1–10, `layouts_b` 11–20), each modelled on
the structure of a different real-world billing system. A vendor's `template`
field picks one; `common.py` holds the shared formatting, logos and blocks.

Diversity is the point: a demo where every invoice rhymes does not look like a
real accounts-payable batch. Layouts differ in reading direction (label-left,
label-above, unlabelled/co-located), in totals placement (bottom-right, centred,
boxed, stacked), in ornament (seals, crests, chrome wordmarks, raster logos),
and in kind (SaaS card, Word table, ERP output, government form with a
detachable stub, utility bill with aging buckets, handwritten pre-printed pad).
"""

from __future__ import annotations

from typing import Callable

from .common import BASE_CSS
from .layouts_a import (
    center_logo, corp_blue, gov_stub, preprinted_form, qb_grid, rule_label,
    saas_card, serif_box, utility, word_form,
)
from .layouts_b import (
    aging, checkbox_form, chrome_gray, cover_sheet, fax_scan, mono_form, panel,
    restoration, seal_serif, vertical_remit,
)
from .plan import Invoice

Layout = Callable[[Invoice, str, int], str]

TEMPLATES: dict[str, Layout] = {
    # layouts_a
    "saas_card": saas_card,
    "word_form": word_form,
    "corp_blue": corp_blue,
    "serif_box": serif_box,
    "center_logo": center_logo,
    "gov_stub": gov_stub,
    "utility": utility,
    "rule_label": rule_label,
    "qb_grid": qb_grid,
    "preprinted_form": preprinted_form,
    # layouts_b
    "seal_serif": seal_serif,
    "aging": aging,
    "panel": panel,
    "checkbox_form": checkbox_form,
    "mono_form": mono_form,
    "vertical_remit": vertical_remit,
    "fax_scan": fax_scan,
    "chrome_gray": chrome_gray,
    "restoration": restoration,
    "cover_sheet": cover_sheet,
}


def render_html(inv: Invoice, entity_name: str) -> str:
    """Full HTML document for one invoice (all pages)."""
    fn = TEMPLATES[inv.vendor.template]
    pages = "".join(fn(inv, entity_name, p) for p in range(1, inv.pages + 1))
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE_CSS}</style>"
            f"</head><body>{pages}</body></html>")
