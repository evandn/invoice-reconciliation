"""Invoice layouts 11–20.

Same contract as `layouts_a`: fn(inv, entity_name, page) -> HTML for one page.
"""

from __future__ import annotations

from .common import (
    bill_to, dates, esc, fmt_date, fmt_money, fmt_qty, job_addr, line_note, logo_html,
    narrative, prop_of, wire_block,
)
from .plan import Invoice


# --- 11. seal_serif — serif, circular seal, licence stack, full-height grid -

def seal_serif(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    items = "".join(
        f'<tr><td class="d">{esc(l.desc)}{f"<div class=small style=margin-top:4px>{esc(line_note(inv, i))}</div>" if i == 0 else ""}</td>'
        f'<td class="q">{int(l.qty)}</td><td class="r2">{fmt_money(l.rate, bare=True)}</td>'
        f'<td class="a">{fmt_money(l.amount, bare=True)}</td></tr>'
        for i, l in enumerate(inv.lines))
    return f"""<style>
.page {{ font-family: 'Liberation Serif', 'Times New Roman', serif; font-size: 9.6pt; }}
.ttl {{ font-size: 23pt; font-weight: bold; text-align: right; }}
.dt {{ margin-left: auto; width: 2.2in; }}
.dt td, .dt th {{ border: 1px solid #111; text-align: center; padding: 2px; }}
.dt th {{ font-weight: normal; font-weight: bold; }}
.lics {{ text-align: right; font-size: 6.6pt; color: #4b5563; line-height: 1.5; }}
.strip th, .strip td {{ border: 1px solid #111; text-align: center; padding: 3px; }}
.strip th {{ font-weight: bold; }}
.grid {{ border: 1px solid #111; height: 5.1in; }}
.grid th {{ border-bottom: 1px solid #111; border-left: 1px solid #111; padding: 3px;
            font-weight: bold; }}
.grid th:first-child {{ border-left: 0; }}
.grid td {{ padding: 3px 6px; vertical-align: top; }}
.grid .q {{ border-left: 1px solid #111; width: 0.6in; text-align: right; }}
.grid .r2 {{ border-left: 1px solid #111; width: 1in; text-align: right; }}
.grid .a {{ border-left: 1px solid #111; width: 1in; text-align: right; }}
.tot {{ border: 1.4px solid #111; width: 2.6in; margin-left: auto; display: flex;
        justify-content: space-between; padding: 7px 12px; }}
.tot b {{ font-size: 15pt; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:56%" class="small">{esc(v.ledger_name)}<br>{esc(v.street)}<br>
      {esc(v.city)} {v.state} {v.zip}<br>PH: {v.phone}<br>EMAIL: ar@{esc(v.web.split("@")[-1])}</td>
    <td><div class="ttl">Invoice</div>
      <table class="dt" style="margin-top:6px">
        <tr><th>Date</th><th>Invoice #</th></tr>
        <tr><td>{d}</td><td>{esc(inv.shown_no)}</td></tr>
      </table>
      <table class="dt" style="margin-top:6px"><tr><th>Terms</th></tr><tr><td>Net 30</td></tr></table></td>
  </tr></table>
  <table style="margin-top:14px"><tr>
    <td style="width:52%;padding-left:40px" class="small">{bill_to(inv, entity_name)}</td>
    <td class="c">{logo_html(v)}</td>
    <td style="width:22%"><div class="lics">Contr. Lic. #{inv.po}59<br>
      DPR Business Lic. #{inv.po}<br>DIR #100000{inv.po}<br>SB Cert. #{inv.po}760</div></td>
  </tr></table>
  <table class="strip" style="margin-top:20px">
    <tr><th style="width:22%">Due Date</th><th style="width:22%">PO #</th><th>Project</th></tr>
    <tr><td>{due or "On receipt"}</td><td>{inv.po}</td><td>{esc(inv.site)}</td></tr>
  </table>
  <table class="grid" style="margin-top:8px">
    <tr><th>Description</th><th class="q">QTY</th><th class="r2">Rate</th><th class="a">Amount</th></tr>
    {items}
  </table>
  <!-- The totals box gets its own row, with the legalese BELOW it rather than
       beside it. `_amount_label_text` reads every token left of the value on the
       same line, and this legalese contains "rate" — an AMOUNT_ANTI label. Sat
       alongside, it vetoes the total and the amount becomes ungroundable. -->
  <div class="tot" style="margin-top:8px"><b>Total Due</b><b>{fmt_money(inv.total)}</b></div>
  <div class="tiny" style="margin-top:10px">Past due accounts will be subject to a 1.5% per month
    interest charge (18% per annum) or at the highest legal rate, whichever is lower. No interest
    charges are applicable until the interest charge reaches $5.00 or more. If any payment(s) are
    returned, for any reason, a flat fee of $150.00 shall be charged.</div>
</div>"""


# --- 12. aging — grey-header boxes, totals stack, aging bucket table -------

def aging(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    items = "".join(
        f'<tr><td class="b">#{inv.po} - {esc(l.desc)}</td><td></td><td></td>'
        f'<td class="r b">{fmt_money(l.amount)}</td></tr>' for l in inv.lines)
    return f"""<style>
.mt {{ margin-left: auto; width: 2.5in; }}
.mt th {{ background: #6b7280; color: #fff; font-size: 8.4pt; padding: 2px; border: 1px solid #4b5563; }}
.mt td {{ border: 1px solid #9ca3af; text-align: center; padding: 2px; font-size: 8.6pt; }}
.bx .hd {{ background: #6b7280; color: #fff; font-weight: bold; padding: 2px 6px; font-size: 8.6pt; }}
.bx .bd {{ border: 1px solid #9ca3af; border-top: 0; padding: 4px 6px; height: 0.85in;
           font-size: 8.6pt; }}
.tbl th {{ background: #6b7280; color: #fff; text-align: left; padding: 3px 6px; font-size: 8.6pt; }}
.tbl th.r {{ text-align: right; }}
.tbl td {{ padding: 4px 6px; }}
.sum {{ margin-left: auto; width: 2.6in; }}
.sum td {{ padding: 2px 6px; font-size: 8.8pt; }}
.sum td.k {{ text-align: right; }}
.sum td.v {{ text-align: right; width: 40%; border-bottom: 1px solid #9ca3af; }}
.age th {{ background: #6b7280; color: #fff; border: 1px solid #4b5563; padding: 4px;
           font-size: 8.2pt; }}
.age td {{ border: 1px solid #9ca3af; text-align: center; padding: 5px; font-size: 8.6pt; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:52%">{logo_html(v)}</td>
    <td><div class="c" style="font-size:13pt;margin-bottom:5px">Invoice &nbsp; {esc(inv.shown_no)}</div>
      <table class="mt">
        <tr><th>Date</th><th>PO#</th></tr>
        <tr><td>{d}</td><td>{inv.po}</td></tr>
        <tr><th>AM</th><th>Terms</th></tr>
        <tr><td>A. McConnell</td><td>Net 30</td></tr>
      </table></td>
  </tr></table>
  <div class="small" style="margin-top:16px">{esc(v.ledger_name)}<br>{esc(v.street)}<br>
    {esc(v.city)}, {v.state} {v.zip}<br>P: {v.phone}<br>AR@{esc(v.web.split("@")[-1])}</div>
  <table style="margin-top:16px"><tr>
    <td style="width:44%"><div class="bx"><div class="hd">Bill To</div>
      <div class="bd">{bill_to(inv, entity_name)}</div></div></td>
    <td style="width:8%"></td>
    <td><div class="bx"><div class="hd">Property Address</div>
      <div class="bd">{job_addr(inv)}</div></div></td>
  </tr></table>
  <table class="tbl" style="margin-top:34px">
    <tr><th>Item</th><th></th><th></th><th class="r">Amount</th></tr>{items}
  </table>
  <table class="sum" style="margin-top:4.2in">
    <tr><td class="k">Subtotal</td><td class="v">{fmt_money(inv.subtotal)}</td></tr>
    <tr><td class="k b">Total</td><td class="v b">{fmt_money(inv.total)}</td></tr>
    <tr><td class="k">Credits/Payments</td><td class="v">($0.00)</td></tr>
    <tr><td class="k b">Balance Due</td><td class="v b" style="border-bottom:0">
        {fmt_money(inv.total)}</td></tr>
  </table>
  <table class="age" style="margin-top:16px">
    <tr><th>Current</th><th>1-30 Days<br>Past Due</th><th>31-60 Days<br>Past Due</th>
        <th>61-90 Days<br>Past Due</th><th>90+ Days<br>Past Due</th></tr>
    <tr><td>{fmt_money(inv.total)}</td><td>$0.00</td><td>$0.00</td><td>$0.00</td><td>$0.00</td></tr>
  </table>
  <div class="c small" style="margin-top:10px">p {v.phone}<br>AR@{esc(v.web.split("@")[-1])}</div>
</div>"""


# --- 13. panel — modern web-invoice: tinted panel + pay button -------------

def panel(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    a = v.accent
    items = "".join(
        f'<tr><td>{i + 1}.</td><td class="b">{esc(l.desc.split(" - ")[0][:20])}</td>'
        f'<td>{esc(l.desc)}<div class="small muted">{esc(line_note(inv, i))}</div></td>'
        f'<td class="r">{int(l.qty)}</td><td class="r">{fmt_money(l.rate)}</td>'
        f'<td class="r">{fmt_money(l.amount)}</td></tr>' for i, l in enumerate(inv.lines))
    return f"""<style>
.page {{ padding: 0.5in 0; }}
.pad {{ padding: 0 0.6in; }}
.ttl {{ color: {a}; font-size: 14pt; font-weight: bold; letter-spacing: -0.3px; }}
.pnl {{ background: #eef4fb; padding: 22px 0.6in; margin-top: 22px; }}
.dash {{ border-top: 1px dashed #b6c6da; margin: 18px 0; }}
.tbl th {{ text-align: left; font-size: 8.4pt; font-weight: normal; color: #374151;
           padding: 5px 4px; border-bottom: 1px solid #e5e7eb; }}
.tbl th.r {{ text-align: right; }}
.tbl td {{ padding: 8px 4px; vertical-align: top; }}
.card {{ display: inline-block; width: 26px; height: 17px; border-radius: 3px; margin-right: 4px;
         font-size: 5.4pt; color: #fff; text-align: center; line-height: 17px;
         font-weight: bold; }}
.btn {{ background: {a}; color: #fff; border-radius: 22px; padding: 12px 0; width: 2.7in;
        text-align: center; font-size: 12pt; margin-top: 18px; }}
</style>
<div class="page">
  <div class="pad"><table><tr>
    <td style="width:30%"><div class="ttl">INVOICE</div>
      <div class="small b" style="margin-top:6px">{esc(v.ledger_name.upper())}</div>
      <div class="small muted">{esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}</div></td>
    <td style="width:34%;padding-top:22px" class="small muted">ar@{esc(v.web.split("@")[-1])}<br>
      {v.phone}<br>https://{esc(v.web.split("@")[-1])}/</td>
    <td class="r">{logo_html(v)}</td>
  </tr></table></div>
  <div class="pnl">
    <table><tr>
      <td style="width:50%"><div class="small b">Bill to</div>
        <div style="margin-top:5px">{bill_to(inv, entity_name)}</div></td>
      <td><div class="small b">Ship to</div>
        <div style="margin-top:5px">{job_addr(inv)}</div></td>
    </tr></table>
    <div class="dash"></div>
    <table><tr>
      <td style="width:50%"><div class="small b">Invoice details</div>
        <div style="margin-top:5px">Invoice no.: {esc(inv.shown_no)}<br>Terms: Net 30<br>
          Invoice date: {d}<br>Due date: {due or "On receipt"}</div></td>
      <td style="padding-top:16px">P.O. Number: PO# {inv.po}<br>Job Location: {esc(inv.site)}</td>
    </tr></table>
  </div>
  <div class="pad" style="margin-top:24px">
    <table class="tbl">
      <tr><th style="width:4%">#</th><th style="width:18%">Product or service</th>
          <th>Description</th><th class="r">Qty</th><th class="r">Rate</th>
          <th class="r">Amount</th></tr>{items}
    </table>
    <table style="margin-top:14px"><tr>
      <td style="width:52%"><div class="ttl" style="font-size:12pt">Ways to pay</div>
        <div style="margin-top:8px">
          <span class="card" style="background:#1a1f71">VISA</span>
          <span class="card" style="background:#eb001b">MC</span>
          <span class="card" style="background:#f47216">DISC</span>
          <span class="card" style="background:#016fd0">AMEX</span>
          <span class="card" style="background:#6b7280">BANK</span></div>
        <p class="small" style="margin-top:8px">If ACH is preferred, please send us your ACH form
          to ar@{esc(v.web.split("@")[-1])} and we will happily send it to you. We accept CASH,
          ZELLE, CREDIT or Business CHECKS. Thank you.</p>
        <div class="btn">View and pay</div></td>
      <td style="padding-top:6px"><table>
        <tr><td class="small">Subtotal</td><td class="r">{fmt_money(inv.subtotal)}</td></tr>
        <tr><td class="small">Tax</td><td class="r">{fmt_money(inv.tax)}</td></tr>
        <tr style="border-top:1px solid #e5e7eb"><td style="padding-top:6px">Total</td>
            <td class="r" style="padding-top:6px;font-size:15pt;font-weight:bold">
              {fmt_money(inv.total)}</td></tr>
      </table></td>
    </tr></table>
  </div>
</div>"""


# --- 14. checkbox_form — service form with tick grids ----------------------

def checkbox_form(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    p = prop_of(inv)
    pests = ["Ants", "Spiders", "Sowbugs", "Earwigs", "Cockroaches", "Crickets", "Rats", "Mice",
             "Bees", "Wasps", "Gophers", "Squirrels", "Meadow Voles", "Silverfish",
             "Pantry Pests", "Snails", "Gnats/Flies", "Pest Birds", "Fleas", "Snakes",
             "Bats", "Mosquitos", "Bed Bugs", "Other"]
    ticked = {0, 1, 2, 3, 4, 5, 6, 7}
    cols = ""
    for c in range(4):
        cells = "".join(
            f'<div>{"&#9746;" if i in ticked else "&#9744;"} {pests[i]}</div>'
            for i in range(c * 6, min((c + 1) * 6, len(pests))))
        cols += f'<td>{cells}</td>'
    ext = ["Common Areas", "Building Perimeters", "Walks/Entries", "Disposal Areas",
           "Overhangs", "Planters", "Embankments", "Other"]
    inte = ["Common Areas", "Hallways", "Kitchen/Lunchroom", "Restrooms", "Office Areas",
            "Living Areas", "Attic Space", "Ceiling"]
    extc = "".join(f'<div>{"&#9746;" if i < 4 else "&#9744;"} {x}</div>' for i, x in enumerate(ext))
    intc = "".join(f'<div>{"&#9746;" if i < 1 else "&#9744;"} {x}</div>' for i, x in enumerate(inte))
    svc = "".join(f'<tr><td>{esc(l.desc)}</td><td class="r">{fmt_money(l.amount)}</td></tr>'
                  for l in inv.lines)
    return f"""<style>
.page {{ font-family: 'Liberation Serif', 'Times New Roman', serif; font-size: 8.2pt; }}
.idbox {{ border: 1.6px solid #b91c1c; text-align: center; padding: 3px 20px;
          font-size: 13pt; color: #b91c1c; font-weight: bold; }}
.sticky {{ position: absolute; top: 0.3in; right: 0.55in; width: 34px; height: 22px;
           background: #fde047; border: 1px solid #ca8a04; }}
.svc {{ border: 1.2px solid #111; margin-top: 8px; }}
.svc td {{ border-bottom: 1px solid #111; padding: 3px 8px; height: 17px; }}
.svc td.r {{ text-align: right; border-left: 0; width: 26%; }}
.sec {{ font-weight: bold; font-size: 7.6pt; border-bottom: 1px solid #111; margin-top: 9px;
        letter-spacing: 0.3px; }}
.ck td {{ font-size: 7pt; padding: 1px 6px 1px 0; line-height: 1.5; }}
.grn {{ color: #15803d; }}
.sig {{ border: 1px solid #111; margin-top: 8px; }}
.sig td {{ padding: 6px 8px; }}
.hand {{ font-family: 'DejaVu Serif', serif; font-style: italic; }}
.stub td {{ padding: 4px 8px; font-size: 7.4pt; }}
.hl {{ background: #d1d5db; font-weight: bold; padding: 2px 6px; display: inline-block; }}
.fld {{ border-bottom: 1px solid #111; display: inline-block; min-width: 130px; }}
</style>
<div class="page">
  <div class="sticky"></div>
  <table><tr>
    <td style="width:46%">{logo_html(v)}
      <div class="c small" style="margin-top:4px"><b>{esc(v.street)}, {esc(v.city)} {v.state} {v.zip}</b><br>
        tel: {v.phone} &nbsp; fax: {v.phone}<br>23-{inv.po}<br>
        email: service@{esc(v.web.split("@")[-1])} &nbsp; {esc(v.web.split("@")[-1])}</div></td>
    <td class="r"><div style="font-size:14pt;font-weight:bold">INVOICE</div>
      <div class="idbox" style="margin:4px 0 0 auto;width:2in">{esc(inv.shown_no)}</div>
      <div class="tiny" style="margin-top:2px">Service for {esc(fmt_date(inv.shown_date, "Month YYYY"))}
        &nbsp;&nbsp; Our 41st Year!</div>
      <!-- `Service for <Month YYYY>` and `SERVICE DATE:` are both anti-labels, so
           without an explicit Invoice Date this form has no date the pipeline may
           trust — it matched only weakly and dropped the group to couldn't-verify. -->
      <div style="margin-top:6px"><b>Invoice Date:</b> {d}</div>
      <div style="margin-top:3px;font-size:11pt"><b>Account #</b>
        <span class="grn b">{inv.po}</span></div></td>
  </tr></table>
  <table style="margin-top:6px"><tr>
    <td style="width:50%"><div class="small">WO: {inv.po}</div>
      <div style="margin-top:12px">{bill_to(inv, entity_name)}</div>
      <div style="margin-top:8px"><b>CONTACT:</b> L. Aguirre</div>
      <div><b>NOTES:</b> <span style="color:#b91c1c">Exterior only, excludes annex</span></div></td>
    <td><div class="b">SERVICE ADDRESS:</div>
      <div>WO: {inv.po}<br>{esc(p.street)}<br>{esc(p.city)} &nbsp;&nbsp; {p.zip}</div>
      <table class="svc">
        <tr><td>Set Up Fee</td><td class="r"></td></tr>
        <tr><td>Rodent Abatement</td><td class="r"></td></tr>
        <tr><td>Bees</td><td class="r"></td></tr>
        <tr><td>Termites</td><td class="r"></td></tr>
        {svc}
        <tr><td class="b r" style="text-align:right">Total</td>
            <td class="r b">{fmt_money(inv.total)}</td></tr>
      </table></td>
  </tr></table>
  <div style="margin-top:10px" class="small">&#9744; <span class="grn b">LEED Certified Property</span>
    (if box is checked see separate Leed report)</div>
  <div class="sec">COVERED PESTS:</div>
  <table class="ck"><tr>{cols}</tr></table>
  <table style="margin-top:8px"><tr>
    <td style="width:50%"><div class="sec">EXTERIOR AREAS TREATED :</div>
      <table class="ck"><tr><td>{extc[:len(extc)//2]}</td><td>{extc[len(extc)//2:]}</td></tr></table></td>
    <td><div class="sec">INTERIOR AREAS TREATED :</div>
      <table class="ck"><tr><td>{intc[:len(intc)//2]}</td><td>{intc[len(intc)//2:]}</td></tr></table></td>
  </tr></table>
  <div class="sec">CHEMICALS APPLIED : &nbsp;&nbsp; AMOUNT &nbsp;&nbsp; EPA #</div>
  <div class="small" style="margin-left:20px">Contrac Blox &nbsp;&nbsp;&nbsp; 7 oz.
    &nbsp;&nbsp;&nbsp; {inv.po}-151</div>
  <div class="tiny" style="margin-top:16px;border-top:1px solid #111;padding-top:5px">
    <b>CONSENT:</b> Authorization and consent is hereby given to {esc(v.name)} to apply legally
    registered pesticides to these premises for pest management service work in accordance with
    the terms and provisions presented in your contract. Please read important information on the
    disclosure form before authorizing service. CAUTION: All pesticides are considered toxic
    chemicals. Customer therefore agrees to inform {esc(v.name)} of any allergic or pregnant
    persons occupying the premises prior to any indoor treatment.</div>
  <table class="sig"><tr>
    <td style="width:46%">Technician: <span class="hand" style="font-size:13pt">&#9998;</span></td>
    <td class="r"><b>SERVICE DATE:</b> {fmt_date(inv.shown_date, "M/D/YYYY")}</td>
  </tr></table>
  <table class="stub" style="margin-top:8px"><tr>
    <td style="width:34%"><span class="hl">PAYMENT DUE UPON RECEIPT</span>
      <div style="margin-top:8px">MAKE CHECK PAYABLE AND REMIT TO:</div>
      <div style="margin-top:6px;font-size:12pt;font-weight:bold">{esc(v.name)}</div>
      <div>{esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}</div></td>
    <td style="width:32%"><div class="c b">TO PAY BY CREDIT CARD:</div>
      <div style="margin-top:6px">CARD#: <span class="fld"></span><br>
        EXP. DATE: <span class="fld" style="min-width:60px"></span>
        BILLING ZIP: <span class="fld" style="min-width:50px"></span><br>
        AMOUNT: <span class="fld" style="min-width:80px"></span><br>
        SIGNATURE: <span class="fld"></span></div></td>
    <td><div class="tiny" style="background:#e5e7eb;padding:6px">TO ENSURE PROPER CREDIT TO YOUR
        ACCOUNT, WRITE YOUR INVOICE NUMBER ON YOUR CHECK &amp; RETURN THIS STUB WITH YOUR PAYMENT.</div>
      <div class="r" style="margin-top:10px;font-size:11pt"><b>Invoice No:</b>
        <span class="grn b">{esc(inv.shown_no)}</span></div>
      <div class="r" style="margin-top:6px;font-size:11pt"><b>Invoice Total: {fmt_money(inv.total)}</b></div></td>
  </tr></table>
</div>"""


# --- 15. mono_form — greyscale bordered form + detach bar + remit stub -----

def mono_form(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    # The ticket line echoes `d`, never a full date of its own. A month-only vendor
    # must print NO day anywhere: one stray `08/01/26` here hands the pipeline a
    # full date, and the capped-confidence fixture silently verifies instead.
    body = "<br>".join(
        [f"--- {d} &nbsp; Ticket {inv.po} ---", "Requested By T. Davis"] +
        [esc(l.desc) for l in inv.lines])
    return f"""<style>
.hdt {{ margin-left: auto; width: 2.5in; }}
.hdt td {{ border: 1px solid #111; padding: 4px 8px; font-size: 9pt; }}
.hdt .k {{ background: #d1d5db; font-weight: bold; width: 46%; }}
.strip td {{ border: 1px solid #111; padding: 4px 8px; }}
.strip .k {{ font-weight: bold; font-size: 8pt; }}
.grid {{ border: 1px solid #111; border-top: 0; height: 3.1in; }}
.grid th {{ background: #d1d5db; border: 1px solid #111; padding: 4px; font-size: 8.6pt; }}
.grid td {{ border-left: 1px solid #111; padding: 5px 6px; vertical-align: top; }}
.grid td:first-child {{ border-left: 0; }}
.tot td {{ border: 1px solid #111; padding: 3px 8px; font-size: 8.6pt; }}
.tot .k {{ background: #d1d5db; font-weight: bold; }}
.tot .v {{ text-align: right; width: 1.5in; }}
.cut {{ background: #d1d5db; border: 1px solid #6b7280; text-align: center; font-size: 7.6pt;
        padding: 3px; margin: 26px 0 14px; }}
.att {{ border: 1px solid #111; padding: 6px 8px; height: 1.1in; }}
.rem {{ border: 1px solid #111; padding: 3px 8px; display: inline-block; font-weight: bold;
        font-size: 8pt; }}
.stb td {{ border: 1px solid #111; padding: 3px 8px; font-size: 8.4pt; }}
.stb .k {{ background: #d1d5db; font-weight: bold; width: 46%; }}
.stb .v {{ text-align: right; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:52%;padding-left:44px" class="small">{esc(v.ledger_name)}<br>{esc(v.street)}<br>
      {esc(v.city)}, {v.state} {v.zip}<br>{v.phone}</td>
    <td><table class="hdt">
      <tr><td class="k">INVOICE NO.</td><td>{esc(inv.shown_no)}</td></tr>
      <tr><td class="k">DATE</td><td>{d}</td></tr>
    </table></td>
  </tr></table>
  <table style="margin-top:24px"><tr>
    <td style="width:50%;padding-left:44px"><b>CUSTOMER</b>
      <div style="margin-top:10px">{bill_to(inv, entity_name)}</div></td>
    <td><b>SERVICE LOCATION</b><div style="margin-top:10px">{job_addr(inv)}</div></td>
  </tr></table>
  <table class="strip" style="margin-top:22px"><tr>
    <td style="width:38%"><span class="k">TERMS:</span><div style="margin-left:14px">Net 30 Days</div></td>
    <td style="width:26%"><span class="k">CUSTOMER NO.</span><div style="margin-left:14px">{inv.po}</div></td>
    <td><span class="k">P.O. NO.</span><div style="margin-left:14px">WO# {inv.po} - AFE# {inv.po}</div></td>
  </tr></table>
  <table class="grid">
    <tr><th>Description</th><th style="width:14%">Quantity</th><th style="width:12%">Unit of<br>Measure</th>
        <th style="width:14%">Price</th><th style="width:16%">Amount</th></tr>
    <tr><td>{body}</td><td class="r">{fmt_qty(inv.lines[0].qty)}</td><td>Flat Rat</td>
        <td class="r">{fmt_money(inv.subtotal, bare=True)}</td>
        <td class="r">{fmt_money(inv.subtotal, bare=True)}</td></tr>
  </table>
  <table style="margin-top:0"><tr>
    <td style="width:52%"></td>
    <td><table class="tot">
      <tr><td class="k">Sub-Total</td><td class="v">{fmt_money(inv.subtotal, bare=True)}</td></tr>
      <tr><td class="k">Sales Tax</td><td class="v">{fmt_money(inv.tax, bare=True) if inv.tax else ""}</td></tr>
      <tr><td class="k">TOTAL</td><td class="v">{fmt_money(inv.total)}</td></tr>
    </table></td>
  </tr></table>
  <div class="cut">&#9660; &nbsp; TO ENSURE PROPER CREDIT, PLEASE DETACH AND MAIL BOTTOM PORTION
    WITH YOUR PAYMENT &nbsp; &#9660;</div>
  <table><tr>
    <td style="width:50%"><div class="att"><b>ATTENTION:</b>
      <div style="margin-top:8px">{bill_to(inv, entity_name)}</div></div>
      <div style="margin-top:10px"><span class="rem">PLEASE SEND REMITTANCE TO</span>
        <div style="margin-top:6px">{esc(v.name)}<br>P.O. Box {inv.po}<br>
          {esc(v.city)}, {v.state} {v.zip}</div></div></td>
    <td style="padding-left:14px"><table class="stb">
      <tr><td class="k">Customer No.</td><td class="v">{inv.po}</td></tr>
      <tr><td class="k">Job No.</td><td class="v">{inv.po}</td></tr>
      <tr><td class="k">Invoice No.</td><td class="v">{esc(inv.shown_no)}</td></tr>
      <tr><td class="k">Invoice Date</td><td class="v">{d}</td></tr>
      <tr><td class="k">Amount Due</td><td class="v">{fmt_money(inv.total)}</td></tr>
      <tr><td class="k">Amount Remitted</td><td class="v"></td></tr>
    </table></td>
  </tr></table>
  <div class="c small" style="position:absolute;bottom:0.4in;left:0;right:0">
    <b>PAGE &nbsp; {page} &nbsp; OF &nbsp; {inv.pages}</b></div>
</div>"""


# --- 16. vertical_remit — rotated REMIT TO, red amount due, dual totals ----

def vertical_remit(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    a = v.accent
    items = "".join(
        f'<tr><td>{fmt_date(inv.shown_date, "MM-DD")} - {fmt_date(inv.shown_date, "MM-DD")}</td>'
        f'<td>{esc(l.desc)}<div style="margin-left:20px" class="small">Service Location:<br>'
        f'<span style="margin-left:14px">{job_addr(inv)}</span></div></td>'
        f'<td class="c">{int(l.qty)}</td><td class="r">{fmt_money(l.rate)}</td>'
        f'<td class="r">{fmt_money(l.amount)}</td></tr>' for l in inv.lines)
    return f"""<style>
.rem {{ writing-mode: vertical-rl; transform: rotate(180deg); font-size: 7pt;
        letter-spacing: 1px; color: {a}; font-weight: bold; }}
.ttl {{ font-size: 17pt; font-weight: bold; text-align: center; border-bottom: 1px solid #9ca3af;
        padding-bottom: 3px; }}
.kv td {{ padding: 2px 0; font-size: 8.8pt; }}
.kv .k {{ width: 46%; }}
.tbl th {{ background: {a}; color: #fff; text-align: center; padding: 4px; font-size: 8.4pt;
           border: 1px solid #fff; font-weight: normal; }}
.tbl td {{ border: 1px solid #d1d5db; padding: 5px 6px; }}
.mini th {{ background: {a}; color: #fff; padding: 3px; font-size: 8.4pt; font-weight: normal;
            border: 1px solid #fff; }}
.mini td {{ border: 1px solid #d1d5db; text-align: center; padding: 4px; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:8%">{logo_html(v)}</td>
    <td style="width:36%;padding-left:6px">
      <div style="display:flex;gap:6px"><span class="rem">REMIT TO</span>
        <div class="small"><b>{esc(v.name)}</b><br>{esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}<br>
          {v.phone}</div></div></td>
    <td style="width:8%"></td>
    <td><div class="ttl">INVOICE</div>
      <table class="kv" style="margin-top:8px">
        <tr><td class="k">INVOICE NUMBER:</td><td>{esc(inv.shown_no)}</td></tr>
        <tr><td class="k">Invoice Date</td><td>{d}</td></tr>
        <tr><td class="k">DUE DATE:</td><td>{due or "On receipt"}</td></tr>
        <tr><td class="k">CUSTOMER ID:</td><td>1-{inv.po} SPECIAL</td></tr>
      </table></td>
  </tr></table>
  <table style="margin-top:34px"><tr>
    <td style="width:52%"><div class="small b" style="color:{a}">BILL TO</div>
      <div class="b" style="margin-top:4px;font-size:11pt">{esc(inv.site)}-{esc(entity_name.split(",")[0])}</div>
      <div class="small">{esc(prop_of(inv).street)}<br>{esc(prop_of(inv).city)}, {prop_of(inv).state}
        {prop_of(inv).zip}</div></td>
    <td style="padding-top:26px"><table><tr>
      <td class="b" style="color:#b91c1c;font-size:11pt">AMOUNT DUE:</td>
      <td class="b" style="color:#b91c1c;font-size:11pt">{fmt_money(inv.total)}</td>
    </tr></table></td>
  </tr></table>
  <table class="tbl" style="margin-top:24px">
    <tr><th style="width:12%">Period</th><th>Description</th><th style="width:9%">QTY</th>
        <th style="width:12%">Unit Price</th><th style="width:12%">Total</th></tr>{items}
  </table>
  <table style="margin-top:20px"><tr>
    <td style="width:46%"><table class="mini">
      <tr><th>SUBTOTAL</th><th>Tax</th><th>Credit</th><th>Total</th></tr>
      <tr><td>{fmt_money(inv.subtotal)}</td><td>{fmt_money(inv.tax)}</td><td>$0.00</td>
          <td>{fmt_money(inv.total)}</td></tr>
    </table></td>
    <td style="padding-left:26px"><table>
      <tr><td>SUBTOTAL</td><td class="r">{fmt_money(inv.subtotal)}</td></tr>
      <tr><td>TAXES</td><td class="r">{fmt_money(inv.tax)}</td></tr>
      <tr><td style="padding-top:12px;font-size:14pt;font-weight:bold">Total</td>
          <td class="r" style="padding-top:12px;font-size:14pt;font-weight:bold">
            {fmt_money(inv.total)}</td></tr>
    </table></td>
  </tr></table>
  <div style="position:absolute;bottom:0.42in;left:0.64in" class="small">Page {page} / {inv.pages}</div>
  <div style="position:absolute;bottom:0.42in;right:0.64in" class="small">
    E {fmt_date(inv.shown_date, "YYYY-MM-DD")} / 1-{inv.po} SPECIAL</div>
</div>"""


# --- 17. fax_scan — heavy wordmark, boxed id, big work-description box -----

def fax_scan(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    body = "<br><br>".join([f"{esc(v.name)} Job # {inv.po}26", f"Proposal # 26-6-{inv.po}"] +
                           [f"{esc(l.desc)}. {esc(line_note(inv, i))}"
                            for i, l in enumerate(inv.lines)] +
                           ["Maintenance record stickers #{0} have been applied to the equipment "
                            "we serviced. They are a record of this service so please do not remove "
                            "them.".format(inv.po),
                            "We recommend preventative maintenance be performed a minimum of once "
                            "per year. Please call for special PM rates!", "Thank You for your business!"])
    return f"""<style>
.page {{ font-size: 10pt; }}
.nb {{ border: 1.4px solid #111; width: 1.9in; margin-left: auto; text-align: center;
       padding: 4px 0; }}
.nb .k {{ font-size: 9pt; }} .nb .v {{ font-size: 11pt; }}
.nb .pg {{ border-top: 1.4px solid #111; display: flex; justify-content: space-between;
           padding: 3px 10px; margin-top: 4px; }}
.ttl {{ font-size: 21pt; font-weight: bold; font-style: italic; text-align: center; }}
.strip th, .strip td {{ border: 1px solid #111; text-align: center; padding: 3px; }}
.strip th {{ font-weight: normal; }}
.wbox {{ border: 1px solid #111; height: 4.5in; }}
.wbox .hd {{ border-bottom: 1px solid #111; text-align: center; padding: 2px;
             font-style: italic; }}
.wbox .bd {{ padding: 10px 14px; font-size: 9.4pt; }}
.tot {{ border: 1.4px solid #111; width: 3in; display: flex; justify-content: space-between;
        padding: 5px 12px; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:56%">{logo_html(v)}</td>
    <td><div class="nb"><div class="k">Invoice Number:</div><div class="v">{esc(inv.shown_no)}</div>
      <div class="k">Invoice Date</div><div class="v">{d}</div>
      <div class="pg"><span>Page</span><span>{page}</span></div></div></td>
  </tr></table>
  <table style="margin-top:10px"><tr>
    <td style="width:56%"><b>Branch</b> &nbsp; <i>{esc(v.city)}</i>
      <div class="small" style="margin-top:4px"><i>Phone</i> &nbsp; {v.phone} &nbsp;&nbsp;
        <i>Fax</i> &nbsp; {v.phone}</div>
      <div class="tiny">{v.state} Lic # {v.lic or "574446"} - Contractor Lic # {inv.po}</div></td>
    <td><div class="ttl">Invoice</div></td>
  </tr></table>
  <table style="margin-top:8px"><tr>
    <td style="width:52%"><i>SOLD TO:</i>
      <div style="margin-left:24px;margin-top:4px">{bill_to(inv, entity_name)}</div></td>
    <td><i>JOB SITE :</i><div style="margin-top:4px">{job_addr(inv)}</div></td>
  </tr></table>
  <table style="margin-top:12px"><tr>
    <td style="width:50%">Customer ID: {esc(entity_name.split(",")[0])}</td>
    <td class="c"><i><b>Thank You for choosing {esc(v.name)}!</b></i></td>
  </tr></table>
  <table class="strip" style="margin-top:8px">
    <tr><th>Customer PO</th><th>Payment Terms</th><th>Sales Representative</th><th>Payment Due</th></tr>
    <tr><td>WO# {inv.po}</td><td>C.O.D.</td><td>R. Jennings Jr.</td>
        <td>{fmt_date(inv.shown_date, "M/D/YY")}</td></tr>
  </table>
  <div class="wbox" style="margin-top:6px">
    <div class="hd">Description of Work Contracted / Performed and Materials (if any) required.</div>
    <div class="bd">{body}</div>
  </div>
  <table style="margin-top:10px"><tr>
    <td style="width:50%" class="c small">Please remit payment to:<br>{esc(v.name)}<br>
      {esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}</td>
    <td><div class="tot"><b>Total Invoice Amount</b><b>{fmt_money(inv.total, bare=True)}</b></div></td>
  </tr></table>
  <div class="tiny" style="margin-top:8px">This invoice includes sales taxes on all materials used.
    Payments made do not necessarily appear on our invoices. Please refer to your statement for
    payment history and balance due. As per our terms of sale finance charges of 1-1/2% per month
    will be applied to all past due balances.</div>
  <div class="c small" style="margin-top:10px"><i>We would like to hear from you. If you have
    comments for us please email us at comments@{esc(v.web.split("@")[-1])}. We appreciate your
    feedback!</i></div>
</div>"""


# --- 18. chrome_gray — metallic wordmark, bottom-anchored tables -----------

def chrome_gray(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    items = "".join(
        f'<tr><td class="r" style="width:9%">{fmt_qty(l.qty)}</td><td>{esc(l.desc)}</td>'
        f'<td class="c" style="width:7%">EA</td><td class="r" style="width:14%">'
        f'{fmt_money(l.rate, bare=True)}</td><td class="r" style="width:14%">'
        f'{fmt_money(l.amount, bare=True)}</td></tr>' for l in inv.lines)
    return f"""<style>
.ttl {{ font-size: 22pt; font-weight: bold; text-align: right; }}
.nb {{ margin-left: auto; width: 1.7in; }}
.nb .k {{ background: #d1d5db; border: 1px solid #9ca3af; text-align: center; font-size: 8pt;
          font-weight: bold; padding: 1px; }}
.nb .v {{ border: 1px solid #9ca3af; border-top: 0; text-align: center; padding: 2px;
          font-size: 8.8pt; }}
.rule {{ border-top: 2px solid #111; margin: 10px 0 8px; }}
.st th {{ background: #d1d5db; border: 1px solid #9ca3af; font-size: 8pt; padding: 3px; }}
.st td {{ border: 1px solid #9ca3af; padding: 3px 6px; font-size: 8.4pt; }}
.it th {{ background: #d1d5db; border: 1px solid #9ca3af; font-size: 8pt; padding: 3px; }}
.it td {{ padding: 4px 6px; font-size: 8.6pt; }}
.sum td {{ padding: 2px 0; }}
.sum .k {{ text-align: right; padding-right: 16px; }}
.sum .d {{ width: 14px; }}
.sum .v {{ text-align: right; width: 1.1in; }}
.sum .gt td {{ border-top: 1px solid #111; padding-top: 5px; font-size: 13pt; font-weight: bold; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:58%">{logo_html(v)}</td>
    <td><div class="ttl">Invoice</div>
      <div class="nb" style="margin-top:6px">
        <div class="k">Invoice Number</div><div class="v">{esc(inv.shown_no)}</div>
        <div class="k" style="border-top:0">Invoice Date</div><div class="v">{d}</div></div></td>
  </tr></table>
  <div class="c small" style="margin-top:6px;margin-right:32%">{esc(v.street)}<br>
    {esc(v.city)}, {v.state} {v.zip}</div>
  <table style="margin-top:6px"><tr>
    <td style="width:40%"><table class="small">
      <tr><td class="r b" style="width:38%">Phone:</td><td style="padding-left:12px">{v.phone}</td></tr>
      <tr><td class="r b">Fax:</td><td style="padding-left:12px">{v.phone}</td></tr>
    </table></td>
    <td class="c" style="padding-top:12px"><b>Dispatch No.:</b></td>
  </tr></table>
  <table style="margin-top:8px"><tr>
    <td style="width:8%" class="r b small">Bill To:</td>
    <td style="width:44%;padding-left:10px" class="small">{bill_to(inv, entity_name)}</td>
    <td style="width:6%" class="r b small">Re:</td>
    <td style="padding-left:10px" class="small">{job_addr(inv)}</td>
  </tr></table>
  <div class="rule"></div>
  <div>{esc(fmt_date(inv.shown_date, "Month YYYY"))} {esc(inv.lines[0].desc)}</div>
  <table class="st" style="margin-top:2.3in">
    <tr><th style="width:14%">Job No</th><th style="width:20%">Customer Job No</th>
        <th style="width:20%">Customer PO</th><th style="width:24%">Payment Terms</th>
        <th>Due Date</th></tr>
    <tr><td>S{inv.po}</td><td></td><td></td><td class="c">Due Upon Receipt</td>
        <td class="c">{due or d}</td></tr>
  </table>
  <table class="it">
    <tr><th>Quantity</th><th>Description</th><th>U/M</th><th>Rate/Unit</th><th>Price</th></tr>
    {items}
  </table>
  <!-- Spacers here are load-bearing: this layout deliberately leaves a big empty
       midriff, but overshoot pushes `Total Due` off a single page and the amount
       becomes unverifiable. Keep the two spacers under ~3.5in combined. -->
  <div class="rule" style="margin-top:1.1in"></div>
  <table class="sum" style="margin-left:auto;width:3.4in">
    <tr><td class="k">Subtotal</td><td class="d">$</td><td class="v">{fmt_money(inv.subtotal, bare=True)}</td></tr>
    <tr><td class="k">Sales Tax (if applicable)</td><td class="d">$</td>
        <td class="v">{fmt_money(inv.tax, bare=True)}</td></tr>
    <tr class="gt"><td class="k">Total Due</td><td class="d">$</td>
        <td class="v">{fmt_money(inv.total, bare=True)}</td></tr>
  </table>
  <div class="c small" style="margin-top:10px;color:#6b7280"><i>Thank you for your business!</i></div>
</div>"""


# --- 19. restoration — boxed logo, serif corporate blocks, lien notice -----

def restoration(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    items = "".join(
        f'<tr><td>{esc(l.desc)}</td><td class="r">{fmt_money(l.rate, bare=True)}</td>'
        f'<td class="r">{fmt_money(l.amount, bare=True)}</td></tr>' for l in inv.lines)
    return f"""<style>
.lgbox {{ border: 1px solid #d1d5db; padding: 8px; width: 2.2in; }}
.srf {{ font-family: 'Liberation Serif', serif; }}
.ttl {{ font-size: 21pt; font-weight: bold; color: {v.accent}; }}
.bx {{ border: 1px solid #111; height: 1.1in; }}
.bx .hd {{ border-bottom: 1px solid #111; padding: 2px 6px; font-size: 8.4pt; font-weight: bold; }}
.bx .bd {{ padding: 4px 6px; font-size: 8.8pt; }}
.mg th {{ background: #d1d5db; border: 1px solid #111; padding: 3px; font-size: 8.4pt;
          font-weight: normal; }}
.mg td {{ border: 1px solid #111; text-align: center; padding: 3px; font-size: 8.6pt; }}
.grid {{ border: 1px solid #111; border-top: 0; height: 2.9in; }}
.grid th {{ background: #d1d5db; border: 1px solid #111; padding: 3px 6px; font-size: 8.6pt;
            text-align: left; }}
.grid th.r {{ text-align: right; }}
.grid td {{ padding: 5px 6px; }}
.tot {{ border: 1px solid #111; width: 2.9in; margin-left: auto; }}
.tot td {{ padding: 4px 8px; font-size: 8.8pt; }}
.tot .v {{ text-align: right; }}
.tot .gt td {{ border-top: 1px solid #111; font-weight: bold; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:34%"><div class="lgbox">{logo_html(v)}</div></td>
    <td style="width:26%" class="srf small"><b>Restoration Specialist</b><br>
      <b>Residential/Commercial</b><br><b>General Contractor</b><br>
      <b style="font-size:7.4pt">TIN: 36-{inv.po}</b></td>
    <td class="srf"><b style="font-size:11pt">{esc(v.ledger_name)}</b><br>
      <span class="small">{esc(v.name)}<br>{esc(v.street)}<br>{esc(v.city)} {v.state} {v.zip}<br>
        {v.phone}</span></td>
  </tr></table>
  <table style="margin-top:6px"><tr>
    <td style="width:52%"><div class="ttl">Invoice</div></td>
    <td class="srf tiny r"><i>An independent business<br>licensed to serve you by<br>
      {esc(v.name)}</i></td>
  </tr></table>
  <table style="margin-top:8px"><tr>
    <td style="width:46%"><div class="bx"><div class="hd">Bill To:</div>
      <div class="bd">{bill_to(inv, entity_name)}</div></div></td>
    <td style="width:5%"></td>
    <td><div class="bx"><div class="hd">Service Address:</div>
      <div class="bd">{job_addr(inv)}</div></div></td>
  </tr></table>
  <table class="mg" style="margin-top:22px">
    <tr><th style="width:26%">Customer ID</th><th>Customer PO/ Claim No</th>
        <th style="width:26%">Payment Terms</th></tr>
    <tr><td>{inv.po}</td><td>{inv.po}</td><td>30DY</td></tr>
    <tr><th>Project Manager</th><th>Invoice Number</th><th>Invoice Date</th><th>Due Date</th></tr>
    <tr><td>CAM Admin</td><td>{esc(inv.shown_no)}</td><td>{d}</td>
        <td class="b">{due or "On receipt"}</td></tr>
  </table>
  <table class="grid">
    <tr><th>Description</th><th class="r" style="width:22%">Unit Price</th>
        <th class="r" style="width:18%">Amount</th></tr>{items}
  </table>
  <p class="small" style="margin-top:16px">Thank you for allowing {esc(v.name)} the opportunity to
    be of service to you. If a claim has been filed, this invoice has been submitted to your
    insurance. Please contact your adjuster regarding claim and payment status.</p>
  <p class="small">If you have questions regarding the services billed, please contact your project
    manager. All other payment inquiries may be made by contacting the Accounts Receivable
    department at {v.phone}.</p>
  <table style="margin-top:16px"><tr>
    <td style="width:52%"><div class="small b">For MO Residents:</div>
      <div class="tiny" style="margin-top:4px">Notice to Owner: Failure of this contractor to pay
        those persons supplying materials or services to complete this contract can result in the
        filing of a mechanic's lien on the property which is a subject of this contract pursuant to
        chapter 429, RSMO. To avoid this result you may ask this contractor for "lien waivers" from
        all persons supplying material or service for the work described in this contract.</div></td>
    <td><table class="tot">
      <tr><td>Invoice Amount:</td><td class="v">{fmt_money(inv.subtotal)}</td></tr>
      <tr><td>Sales Tax</td><td class="v">{fmt_money(inv.tax, bare=True)}</td></tr>
      <tr><td>Payment/Credit Applied:</td><td class="v">$0.00</td></tr>
      <tr class="gt"><td>Amount Due</td><td class="v">{fmt_money(inv.total)}</td></tr>
    </table></td>
  </tr></table>
  <div class="c b" style="margin-top:22px;font-size:12pt">You can now pay your bill online.
    Visit us at {esc(v.web.split("@")[-1])}.</div>
</div>"""


# --- 20. cover_sheet — a mailing cover page, then the invoice --------------
# Page 1 is nothing but a windowed-envelope address block in monospace: the
# invoice itself starts on page 2 (so page 1 carries no field values at all).

def cover_sheet(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    if page == 1:
        return f"""<style>
.mono {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 9.4pt; letter-spacing: 0.5px; }}
</style>
<div class="page">
  <div class="mono" style="margin-top:1in;margin-left:0.4in;color:#6b7280">
    {inv.po} - {esc(inv.rows[0].property.upper())}</div>
  <div class="mono b" style="margin-top:0.3in;margin-left:0.4in">
    PROPERTY MANAGER<br>{esc(entity_name.upper())}<br>C/O PROPERTY MANAGER<br>
    1820 CAMINO VISTA DR STE 410<br>COLTON, CA 92324-3921</div>
</div>"""
    items = "".join(
        f'<tr><td>{esc(l.desc)}</td><td class="c">{int(l.qty)}</td>'
        f'<td class="r">{fmt_money(l.rate)}</td><td class="r">{fmt_money(l.amount)}</td></tr>'
        for l in inv.lines)
    return f"""<style>
.hd {{ border-bottom: 3px solid {v.accent}; padding-bottom: 8px; }}
.ttl {{ font-size: 19pt; font-weight: bold; letter-spacing: 3px; color: {v.accent}; }}
.kv {{ margin-left: auto; width: 2.7in; }}
.kv td {{ padding: 2px 0; font-size: 8.8pt; }}
.kv .k {{ font-weight: bold; }} .kv .v {{ text-align: right; }}
.tbl th {{ border-top: 1px solid #111; border-bottom: 1px solid #111; text-align: left;
           padding: 5px 6px; font-size: 8.6pt; }}
.tbl th.r {{ text-align: right; }} .tbl th.c {{ text-align: center; }}
.tbl td {{ padding: 7px 6px; border-bottom: 1px solid #f3f4f6; }}
</style>
<div class="page">
  <div class="hd"><table><tr>
    <td style="width:52%">{logo_html(v)}</td>
    <td class="r"><div class="ttl">INVOICE</div>
      <div class="small muted" style="margin-top:3px">{esc(v.street)} &middot; {esc(v.city)},
        {v.state} {v.zip} &middot; {v.phone}</div></td>
  </tr></table></div>
  <table style="margin-top:22px"><tr>
    <td style="width:50%"><div class="small b">BILL TO</div>
      <div style="margin-top:5px">{bill_to(inv, entity_name)}</div>
      <div class="small b" style="margin-top:14px">JOB SITE</div>
      <div style="margin-top:5px">{job_addr(inv)}</div></td>
    <td><table class="kv">
      <tr><td class="k">Invoice Number</td><td class="v">{esc(inv.shown_no)}</td></tr>
      <tr><td class="k">Invoice Date</td><td class="v">{d}</td></tr>
      <tr><td class="k">Due Date</td><td class="v">{due or "On receipt"}</td></tr>
      <tr><td class="k">Terms</td><td class="v">Net 30</td></tr>
      <tr><td class="k">Customer No.</td><td class="v">{inv.po}</td></tr>
      <tr><td class="k">Contract Lic</td><td class="v">{v.lic or inv.po}</td></tr>
    </table></td>
  </tr></table>
  <table class="tbl" style="margin-top:30px">
    <tr><th>Description</th><th class="c">Qty</th><th class="r">Rate</th><th class="r">Amount</th></tr>
    {items}
  </table>
  <table style="margin-top:14px"><tr><td></td><td style="width:2.6in"><table>
    <tr><td>Subtotal</td><td class="r">{fmt_money(inv.subtotal)}</td></tr>
    <tr><td>Sales Tax</td><td class="r">{fmt_money(inv.tax)}</td></tr>
    <tr style="border-top:2px solid {v.accent}"><td style="padding-top:6px" class="b">Total Due</td>
        <td class="r b" style="padding-top:6px;font-size:13pt">{fmt_money(inv.total)}</td></tr>
  </table></td></tr></table>
  <div class="tiny" style="margin-top:34px;border-top:1px solid #e5e7eb;padding-top:8px">
    {wire_block(v, inv)}<br>
    Remit within 30 days. Finance charges of 1.5% per month apply to past-due balances.</div>
  <div style="position:absolute;bottom:0.42in;right:0.64in" class="small">Page {page} of {inv.pages}</div>
</div>"""
