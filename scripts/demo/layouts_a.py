"""Invoice layouts 1–10.

Each is modelled on the *structure* of a distinct real-world billing system —
field-service SaaS, a Word table, corporate ERP, a serif form, and so on. No
text, value or design is lifted from any real invoice; only the shapes are.

Contract: fn(inv, entity_name, page) -> HTML fragment for one page.
"""

from __future__ import annotations

from .common import (
    BANK, bill_to, dates, esc, fmt_date, fmt_money, fmt_qty, job_addr, line_note,
    logo_html, narrative, prop_of, wire_block,
)
from .plan import Invoice


# --- 1. saas_card — modern field-service SaaS ------------------------------
# Logo left, address right with NO company name (so a raster-logo vendor's name
# lives only in pixels), bordered invoice card, grey uppercase meta columns.

def saas_card(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    p = prop_of(inv)
    items = "".join(
        f'<tr><td>{fmt_date(inv.shown_date, "M/D/YY")}</td><td class="b">{esc(l.desc.split(" - ")[0][:22])}</td>'
        f'<td>{esc(l.desc)}</td><td class="r">{fmt_qty(l.qty)}</td>'
        f'<td class="r">{fmt_money(l.rate)}</td><td class="r">{fmt_money(l.amount)}</td></tr>'
        for l in inv.lines)
    return f"""<style>
.hd {{ display: flex; justify-content: space-between; align-items: flex-start; }}
.vad {{ text-align: right; font-size: 8.4pt; color: #4b5563; }}
.card {{ border: 1.4px solid {v.accent}; width: 3.5in; margin-left: auto; }}
.card .t1 {{ display: flex; justify-content: space-between; align-items: baseline;
             padding: 10px 14px 4px; }}
.card .t1 b {{ font-size: 15pt; }} .card .t1 span {{ font-size: 11pt; }}
.card .kv {{ display: flex; justify-content: space-between; padding: 1px 14px;
             font-size: 8.4pt; color: #4b5563; }}
.card .kv b {{ color: #111; font-weight: normal; }}
.card .tot {{ background: #f3f4f6; margin-top: 8px; padding: 9px 14px; display: flex;
              justify-content: space-between; align-items: baseline; }}
.card .tot .l b {{ font-size: 12.5pt; }} .card .tot .l div {{ font-size: 7.4pt; color: #6b7280; }}
.card .tot .rr b {{ font-size: 15pt; }} .card .tot .rr div {{ font-size: 7.4pt; text-align: right; }}
.meta {{ margin-top: 22px; }}
.meta th {{ text-align: left; font-size: 7pt; letter-spacing: 1.1px; color: #9ca3af;
            font-weight: normal; padding-bottom: 2px; }}
.meta td {{ padding-bottom: 14px; }}
.sec {{ font-size: 11pt; font-weight: bold; margin: 14px 0 5px; }}
.rule {{ border-top: 1px solid #e5e7eb; margin: 10px 0; }}
.tbl th {{ text-align: left; font-size: 7.6pt; color: #6b7280; font-weight: normal;
           padding: 4px 4px; }}
.tbl th.r {{ text-align: right; }}
.tbl td {{ padding: 6px 4px; }}
.tfoot td {{ border-top: 1px solid #111; padding-top: 5px; font-weight: bold; }}
.ft {{ position: absolute; bottom: 0.42in; right: 0.64in; font-size: 8pt; color: #6b7280; }}
</style>
<div class="page">
  <div class="hd">{logo_html(v)}
    <div class="vad">{esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}<br>{v.phone}</div>
  </div>
  <div style="margin-top:34px;display:flex;justify-content:space-between">
    <div style="width:3in"><div class="small muted">Bill To</div>
      <div style="margin-top:5px">{bill_to(inv, entity_name)}</div></div>
    <div class="card">
      <div class="t1"><b>Invoice {esc(inv.shown_no)}</b><span>{d}</span></div>
      <div class="kv"><span>Job Number</span><b>J-26-{inv.po[:4]}</b></div>
      <div class="kv"><span>Payment Terms</span><b>Net 30</b></div>
      <div class="tot"><div class="l"><b>Total Due</b><div>Due Date</div></div>
        <div class="rr"><b>{fmt_money(inv.total)}</b><div>{due or "On receipt"}</div></div></div>
    </div>
  </div>
  <table class="meta"><tr><th>CUSTOMER NAME</th><th>PROPERTY NAME</th><th>PROPERTY ADDRESS</th></tr>
    <tr><td>{esc(entity_name.split(",")[0])}</td><td>{esc(inv.site)}</td>
        <td>{esc(p.street)}<br>{esc(p.city)}, {p.state} {p.zip}</td></tr>
    <tr><th>AUTHORIZED BY</th><th>CUSTOMER WO</th><th>NTE</th></tr>
    <tr><td>G. Wilkes</td><td>{inv.po}</td><td></td></tr>
  </table>
  <div class="rule"></div>
  <div class="sec">Invoice Summary</div>
  <div class="small">{esc(inv.site)} : {esc(p.street)}, {esc(p.city)}</div>
  <p class="small" style="margin:6px 0 0">{esc(narrative(inv))}</p>
  <div class="rule"></div>
  <div class="sec">Parts &amp; Materials</div>
  <table class="tbl">
    <tr><th>Date</th><th>Item Name</th><th>Description</th><th class="r">Quantity</th>
        <th class="r">Unit Price</th><th class="r">Price Subtotal</th></tr>{items}
    <tr class="tfoot"><td colspan="4"></td><td class="r">Total</td>
        <td class="r">{fmt_money(inv.total)}</td></tr>
  </table>
  <div class="ft">Invoice {esc(inv.shown_no)} - Page {page} of {inv.pages}</div>
</div>"""


# --- 2. word_form — a Word table someone has used since 2004 ---------------

def word_form(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    body = "<br><br>".join(
        f"{esc(l.desc.upper())}: {esc(line_note(inv, i))}" for i, l in enumerate(inv.lines))
    return f"""<style>
.page {{ font-family: 'Liberation Serif', 'Times New Roman', serif; font-size: 10.5pt; }}
.lic {{ border-top: 1px solid #111; text-align: center; font-size: 8.4pt; font-weight: bold;
        width: 220px; margin-top: 2px; }}
.banner {{ border: 1.4px solid #111; text-align: center; font-size: 17pt; font-weight: bold;
           margin: 6px 0 10px; padding: 2px 0; }}
.fld {{ border-bottom: 1px solid #111; display: inline-block; min-width: 200px;
        padding: 0 4px; }}
.box {{ border: 1.4px solid #111; height: 5.6in; position: relative; }}
.box .txt {{ padding: 14px 16px; width: 72%; }}
.box .col {{ position: absolute; top: 0; bottom: 0; right: 18%; border-left: 1.4px solid #111; }}
.box .tot {{ position: absolute; bottom: 0; left: 0; right: 0; border-top: 1.4px solid #111;
             display: flex; }}
.box .tot .a {{ flex: 1; text-align: right; padding: 3px 8px; font-weight: bold; }}
.box .tot .b2 {{ width: 18%; border-left: 1.4px solid #111; padding: 3px 8px; text-align: right; }}
.ft {{ text-align: center; font-weight: bold; margin-top: 8px; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:46%">{logo_html(v)}<div class="lic">State License #{v.lic or "520876"}</div></td>
    <td class="r" style="padding-top:20px">
      <!-- The invoice number MUST print somewhere. This layout otherwise shows only
           a WORK ORDER # — an §A.3 anti-label — and the id verdict goes unverified. -->
      <div><b>INVOICE #</b> &nbsp; {esc(inv.shown_no)}</div>
      <div style="margin-top:4px">WORK ORDER #{inv.po}</div></td>
  </tr></table>
  <div class="banner">INVOICE</div>
  <table><tr>
    <td style="width:52%"><table>
      <tr><td class="b r" style="width:30px;padding-top:2px">TO:</td>
          <td>{bill_to(inv, entity_name, br='</div><div class="fld">').join(['<div class="fld">', "</div>"])}</td></tr>
    </table></td>
    <td><b>JOB SITE ADDRESS</b>
      <div class="fld">{esc(inv.site)}</div>
      <div class="fld">{esc(prop_of(inv).street)}</div>
      <div class="fld">{esc(prop_of(inv).city)}, {prop_of(inv).state}</div></td>
  </tr></table>
  <!-- Label/value spacing is a real constraint on the OCR path: flush against the
       rule, OCR returns ONE token ("Invoice Date:Aug 14, 2026") and the value has
       no left-context label. A visible gap makes it two tokens. Keep it well under
       the ~120-unit label gap, though, or the label stops attaching. -->
  <div style="margin:12px 0 10px;text-align:center"><b>Invoice Date:</b>
    <span class="fld" style="min-width:96px;margin-left:14px;padding-left:8px">{d}</span></div>
  <div class="box">
    <div class="col"></div>
    <div class="txt">{body}</div>
    <div class="tot"><div class="a">TOTAL SERVICE</div><div class="b2">{fmt_money(inv.total)}</div></div>
  </div>
  <div class="ft">Mailing Address: {esc(v.street)}, {esc(v.city)}, {v.state} {v.zip}<br>{v.phone}</div>
</div>"""


# --- 3. corp_blue — corporate ERP output, centred totals box ---------------

def corp_blue(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    p = prop_of(inv)
    svc = fmt_date(inv.shown_date, "M/D/YYYY") if not inv.month_only else d
    return f"""<style>
.bar {{ height: 9px; background: {v.accent}; margin: -0.6in -0.64in 0; }}
.bar2 {{ height: 9px; background: {v.accent}; position: absolute; left: 0; right: 0; bottom: 0; }}
.ttl {{ font-size: 21pt; font-weight: bold; color: {v.accent}; text-align: right;
        letter-spacing: -0.5px; }}
.kv {{ margin-left: auto; width: 3.1in; }}
.kv td {{ padding: 1px 0; font-size: 8.4pt; }}
.kv .k {{ text-align: right; font-weight: bold; padding-right: 20px; }}
.kv .v {{ text-align: right; font-weight: bold; }}
.tot {{ background: #e5e7eb; display: flex; justify-content: space-between; padding: 5px 10px;
        margin-top: 5px; }}
.tot b {{ font-size: 11pt; }}
.strip th {{ background: {v.accent}33; text-align: left; padding: 4px 6px; font-size: 7.6pt;
             border-bottom: 1px solid {v.accent}; }}
.strip td {{ padding: 4px 6px; font-size: 8.4pt; }}
.ctr {{ width: 2.9in; margin: 0 auto; }}
.ctr td {{ border: 1px solid #9ca3af; padding: 3px 8px; font-size: 8.6pt; }}
.ctr .k {{ text-align: right; background: #f3f4f6; }}
.ctr .v {{ text-align: right; width: 44%; }}
.ctr .gt td {{ border-top: 2px solid #111; font-weight: bold; font-size: 10.5pt; }}
.ft {{ position: absolute; bottom: 0.34in; left: 0; right: 0; text-align: center;
       font-size: 7.6pt; color: #4b5563; }}
</style>
<div class="page">
  <div class="bar"></div>
  <table style="margin-top:16px"><tr>
    <td style="width:50%">{logo_html(v)}</td><td><div class="ttl">INVOICE</div></td>
  </tr></table>
  <table style="margin-top:10px"><tr>
    <td style="width:48%"><div class="b" style="font-size:11pt">PLEASE REMIT TO</div>
      <div class="small" style="margin-top:4px">{esc(v.name)}<br>PO Box {inv.po}<br>
        {esc(v.city)}, {v.state} {v.zip}<br>Phone: {v.phone}</div></td>
    <td><table class="kv">
      <tr><td class="k">INVOICE NUMBER</td><td class="v">{esc(inv.shown_no)}</td></tr>
      <tr><td class="k">INVOICE DATE</td><td class="v">{d}</td></tr>
      <tr><td class="k">PO NUMBER</td><td class="v">WO#{inv.po}</td></tr>
    </table>
    <div class="tot"><b>TOTAL DUE</b><b>{fmt_money(inv.total)}</b></div></td>
  </tr></table>
  <table style="margin-top:22px"><tr>
    <td style="width:50%;padding-left:44px"><b>BILL TO</b><div class="small" style="margin-top:5px">
      {bill_to(inv, entity_name)}</div></td>
    <td><b>LOCATION</b><div class="small" style="margin-top:5px">{job_addr(inv)}</div></td>
  </tr></table>
  <div style="margin-top:22px" class="small"><b>Service Call</b> &nbsp; {inv.po}-0008 &nbsp;&nbsp;
    {esc(inv.lines[0].desc.upper()[:34])}</div>
  <table class="strip" style="margin-top:14px">
    <tr><th>Salesperson</th><th>Customer Number</th><th>Order Date</th><th>Completion Date</th>
        <th>Payment Terms</th><th>Shipping Method</th></tr>
    <tr><td>R. KUGLER</td><td>{inv.po}</td><td>{svc}</td><td>{svc}</td><td>Net 30</td>
        <td>LOCAL DELIVERY</td></tr>
  </table>
  <table class="ctr" style="margin-top:38px">
    <tr><td class="k">Subtotal</td><td class="v">{fmt_money(inv.subtotal)}</td></tr>
    <tr><td class="k">Tax</td><td class="v">{fmt_money(inv.tax)}</td></tr>
    <tr><td class="k">Amount Paid</td><td class="v">$0.00</td></tr>
    <tr class="gt"><td class="k">Total</td><td class="v">{fmt_money(inv.total)}</td></tr>
  </table>
  <div class="ft">{esc(v.name)}, {esc(v.street)}, {esc(v.city)}, {v.state}, {v.zip}<br>
    Phone {v.phone}</div>
  <div style="position:absolute;bottom:0.5in;right:0.64in" class="small">Page {page} of {inv.pages}</div>
  <div class="bar2"></div>
</div>"""


# --- 4. serif_box — bordered serif form; the multi-property statement ------
# Used by the managing agent: line items carry property tokens, and the wire
# block sits centred INSIDE the description grid (a decoy in body text).

def serif_box(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    per_page = 14
    chunk = inv.lines[(page - 1) * per_page: page * per_page]
    start = (page - 1) * per_page
    rows = "".join(
        f'<tr><td>{esc(l.property_token or "")}{"&nbsp;&nbsp;" if l.property_token else ""}'
        f'{esc(l.desc)}{f" - {esc(l.detail)}" if l.detail else ""}</td>'
        f'<td class="r">{fmt_money(l.amount, bare=True)}</td></tr>'
        for i, l in enumerate(chunk, start))
    wire = f"""<tr><td colspan="2" style="border:0;padding:26px 0 0;text-align:center">
      <b>Please wire funds to {esc(v.name)} per instructions below:</b><br><br>
      <b>Routing #: {BANK["routing"]}</b><br><b>Accounting #: {BANK["account"]}</b><br>
      <b>Bank Name: {BANK["name"]}</b><br><b>Beneficiary: {esc(v.name)}</b><br>
      <b>Broker Lic: 555-{inv.po}</b><br><b>Tax ID: 27-{inv.po}</b><br><br>
      <b>For your protection, we suggest verbal confirmation with your contact of record<br>
      prior to initiating electronic payments.</b></td></tr>""" if page == inv.pages else ""
    total = f"""<div class="tot"><div class="l"></div>
      <div class="rr"><span>Total</span><b>{fmt_money(inv.total)}</b></div></div>""" \
        if page == inv.pages else ""
    return f"""<style>
.page {{ font-family: 'Liberation Serif', 'Times New Roman', serif; font-size: 10pt; }}
.ttl {{ font-size: 22pt; font-weight: bold; text-align: right; }}
.dt {{ margin-left: auto; width: 2.3in; }}
.dt td, .dt th {{ border: 1px solid #111; text-align: center; padding: 3px; }}
.dt th {{ font-weight: normal; }}
.bx {{ border: 1px solid #111; height: 1.45in; }}
.bx .hd {{ border-bottom: 1px solid #111; padding: 2px 6px; }}
.bx .bd {{ padding: 4px 6px; }}
.terms {{ margin-left: auto; width: 1.7in; }}
.terms td {{ border: 1px solid #111; text-align: center; padding: 2px; }}
.grid {{ border: 1px solid #111; margin-top: 6px; }}
.grid th {{ border-bottom: 1px solid #111; padding: 3px; font-weight: normal; }}
.grid th.a {{ border-left: 1px solid #111; }}
.grid td {{ padding: 2px 6px; }}
.grid td.r {{ border-left: 1px solid #111; width: 1.7in; }}
.tot {{ display: flex; border: 1px solid #111; border-top: 0; }}
.tot .l {{ flex: 1; }}
.tot .rr {{ width: 3.1in; border-left: 1px solid #111; display: flex;
            justify-content: space-between; padding: 6px 10px; }}
.tot .rr span {{ font-size: 15pt; font-weight: bold; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:54%">{logo_html(v)}
      <div style="font-size:6.4pt;margin-top:2px">Broker Lic 01874304</div>
      <div class="small">{esc(v.street)}<br>{esc(v.city)} {v.state} &nbsp;{v.zip}<br>
        Phone: {v.phone}</div></td>
    <td><div class="ttl">Invoice</div>
      <table class="dt" style="margin-top:6px">
        <tr><th>Date</th><th>Invoice #</th></tr>
        <tr><td>{d}</td><td>{esc(inv.shown_no)}</td></tr>
      </table></td>
  </tr></table>
  <table style="margin-top:14px"><tr>
    <td style="width:48%"><div class="bx"><div class="hd">Bill To</div>
      <div class="bd">{bill_to(inv, entity_name)}</div></div></td>
    <td style="width:4%"></td>
    <td><div class="bx"><div class="hd">Property</div>
      <div class="bd">{job_addr(inv)}</div></div></td>
  </tr></table>
  <table class="terms" style="margin-top:16px">
    <tr><td>Terms</td></tr><tr><td>Due on receipt</td></tr>
  </table>
  <table class="grid">
    <tr><th>Description</th><th class="a">Amount</th></tr>
    {rows}{wire}
  </table>
  {total}
  <div style="position:absolute;bottom:0.4in;right:0.64in" class="small">Page {page} of {inv.pages}</div>
</div>"""


# --- 5. center_logo — centred mark, dual ACH / cheque remit blocks ---------

def center_logo(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    p = prop_of(inv)
    items = "".join(
        f'<tr class="{"z" if i % 2 else ""}"><td>{esc(l.desc.split(" - ")[0][:22])}</td>'
        f'<td>{esc(l.desc)}</td><td class="r">{fmt_qty(l.qty)}</td>'
        f'<td class="r">{fmt_money(l.rate)}</td><td class="r">{fmt_money(l.amount)}</td></tr>'
        for i, l in enumerate(inv.lines))
    return f"""<style>
.ttl {{ font-size: 16pt; font-weight: bold; color: #1f2937; text-align: right; }}
.kv {{ margin-left: auto; width: 2.6in; }}
.kv td {{ padding: 1px 0; font-size: 8.6pt; }}
.kv .k {{ font-weight: bold; }}
.tbl th {{ background: {v.accent}; color: #fff; text-align: left; padding: 5px 6px;
           font-size: 7.4pt; letter-spacing: 0.4px; }}
.tbl th.r {{ text-align: right; }}
.tbl td {{ padding: 6px 6px; border-bottom: 1px solid #e5e7eb; }}
.tbl tr.z td {{ background: #f7f8fa; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:36%" class="small"><b>{esc(v.name)}</b><br>{esc(v.street)}<br>
      {esc(v.city)}, {v.state} {v.zip}<br>P:{v.phone}<br>{esc(v.web)}</td>
    <td class="c" style="width:28%">{logo_html(v)}</td>
    <td><div class="ttl">INVOICE</div>
      <table class="kv" style="margin-top:6px">
        <tr><td class="k">DATE:</td><td>{d}</td></tr>
        <tr><td class="k">DUE DATE:</td><td>{due or "On receipt"}</td></tr>
        <tr><td class="k">INVOICE # :</td><td>{esc(inv.shown_no)}</td></tr>
        <tr><td class="k">CUST ID:</td><td>{inv.po}</td></tr>
        <tr><td class="k">WO #:</td><td>{inv.po}</td></tr>
        <tr><td class="k">PO #:</td><td></td></tr>
      </table></td>
  </tr></table>
  <table style="margin-top:38px"><tr>
    <td style="width:52%"><b>{esc(entity_name)}</b><br><span class="small">
      c/o Redstone Realty Partners, Inc.<br>1820 Camino Vista Dr, Suite 410<br>
      Colton, CA 92324 US</span></td>
    <td><b>PROPERTY:</b> {esc(inv.site)}<br><span class="small">{esc(p.street)}<br>
      {esc(p.city)}, {p.state} {p.zip} US</span></td>
  </tr></table>
  <table class="tbl" style="margin-top:26px">
    <tr><th>PRODUCT NAME</th><th>ITEM DESCRIPTION</th><th class="r">QUANTITY</th>
        <th class="r">UNIT PRICE</th><th class="r">AMOUNT</th></tr>{items}
    <tr><td colspan="3"></td><td class="r b" style="padding-top:8px">Total</td>
        <td class="r b" style="padding-top:8px">{fmt_money(inv.total)}</td></tr>
  </table>
  <table style="margin-top:34px"><tr>
    <td style="width:56%"><b class="small">ACH Payment to:</b>
      <div class="small" style="margin-left:10px">Bank Account Number: {BANK["account"]}<br>
        Routing Number: {BANK["routing"]}<br>Account Name: {esc(v.name)}<br>
        Account Address: {esc(v.street)} {esc(v.city)}, {v.state} {v.zip}<br>
        <b>Send Payment remit to: ar@{esc(v.web.split("@")[-1])}</b></div></td>
    <td><b class="small">OR Mail check payment to:</b>
      <div class="small" style="margin-top:8px">{esc(v.name)}<br>PO Box {inv.po}<br>
        {esc(v.city)}, {v.state} {v.zip}</div></td>
  </tr></table>
  <p class="small" style="margin-top:18px">3.500% surcharge added to credit card payments</p>
  <div style="position:absolute;bottom:0.55in;left:0.64in" class="small">
    <b>{esc(v.name)}</b><br>{esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}<br>{v.phone}</div>
</div>"""


# --- 6. gov_stub — government form with a detachable remittance stub -------

def gov_stub(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    return f"""<style>
.page {{ font-family: 'Liberation Serif', 'Times New Roman', serif; font-size: 9.4pt; }}
.seal {{ width: 62px; height: 62px; border-radius: 50%; border: 2px solid #111;
         display: flex; align-items: center; justify-content: center; font-size: 6pt;
         text-align: center; line-height: 1.1; }}
.agy {{ text-align: center; font-size: 9.6pt; letter-spacing: 0.3px; }}
.kv td {{ padding: 3px 0; }}
.kv .k {{ text-align: right; padding-right: 12px; }}
.tbl th {{ border-bottom: 1px solid #111; font-weight: normal; padding: 4px 8px;
           text-align: left; }}
.tbl td {{ padding: 4px 8px; }}
.warn {{ text-align: center; font-weight: bold; margin-top: 34px; }}
.cut {{ border-top: 1px dashed #111; margin: 26px 0 10px; text-align: center;
        font-size: 7.4pt; }}
.stub {{ border: 1.6px solid #111; text-align: center; font-size: 15pt; letter-spacing: 1px;
         padding: 3px; width: 4.2in; margin: 0 auto 14px; }}
.digits {{ display: flex; }}
.digits i {{ width: 15px; height: 19px; border: 1px solid #111; border-left: 0;
             display: inline-block; }}
.digits i:first-child {{ border-left: 1px solid #111; }}
.ocr {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 9pt; letter-spacing: 2px;
        text-align: center; margin-top: 20px; }}
.vert {{ position: absolute; left: 0.18in; top: 3in; writing-mode: vertical-rl;
         font-family: 'DejaVu Sans Mono', monospace; font-size: 5.4pt; }}
</style>
<div class="page">
  <div class="vert">DIR00694_1_1000007930020000000000010</div>
  <table><tr>
    <td style="width:9%"><div class="seal">STATE<br>SEAL</div></td>
    <td style="width:41%" class="small">{esc(v.city)} District Office<br>{esc(v.street)}<br>
      {esc(v.city)}, {v.state} {v.zip}
      <div style="margin-top:14px;font-size:10.5pt;letter-spacing:1px">CONVEYANCE INVOICE</div></td>
    <td><div class="agy">{esc(v.ledger_name.upper())}<br>DIVISION OF ELEVATOR SAFETY</div></td>
  </tr></table>
  <table style="margin-top:16px"><tr>
    <td style="width:46%" class="small">
      <div style="font-family:'DejaVu Sans Mono',monospace;font-size:6pt">
        T4 P002 S000946 **************AUTO**MIXED AADC 956</div>
      <div style="margin-top:8px">{bill_to(inv, entity_name)}</div></td>
    <td><table class="kv">
      <tr><td class="k">Remit payment to:</td><td>PO BOX {inv.po}<br>{esc(v.city)}, {v.state} {v.zip}</td></tr>
      <tr><td class="k">Date:</td><td>{d}</td></tr>
      <tr><td class="k">Invoice Due Date:</td><td>{due or "On receipt"}</td></tr>
      <tr><td class="k">Total Due:</td><td>{fmt_money(inv.total)}</td></tr>
      <tr><td class="k">Conveyance Location:</td><td>{esc(prop_of(inv).street.upper())}</td></tr>
    </table></td>
  </tr></table>
  <table class="tbl" style="margin-top:34px">
    <tr><th>Invoice Nbr</th><th>Inspect Date</th><th>Conveyance Nbr</th><th>Owner Id</th>
        <th>Inspector</th><th>Inspect Fee</th></tr>
    <tr><td>{esc(inv.shown_no)}</td><td>{fmt_date(inv.shown_date, "MM/DD/YYYY")}</td>
        <td>{inv.po}</td><td>WCL</td><td>KS{inv.po[:3]}</td>
        <td>{fmt_money(inv.total)}</td></tr>
  </table>
  <div class="warn">100% PENALTY FOR INVOICES NOT PAID WITHIN 60 DAYS. LABOR CODE SECTION 7314.<br>
    RETAIN THIS PORTION FOR YOUR RECORDS.</div>
  <p class="c small" style="margin-top:14px">If requirements have been written by the Division,
    they will need to be satisfied prior to the issuance of a permit.</p>
  <div class="c b" style="margin-top:16px">PLEASE DETACH REMITTANCE PORTION AND RETURN WITH PAYMENT</div>
  <div class="cut">&#9650; Detach here and return this portion with <u>check</u> payment &#9650;</div>
  <div class="stub">CONVEYANCE INVOICE REMITTANCE</div>
  <table><tr>
    <td style="width:46%">{logo_html(v)}
      <div class="small" style="margin-top:22px">{bill_to(inv, entity_name)}</div></td>
    <td><table class="kv" style="font-size:8.4pt">
      <tr><td class="k" style="text-align:left">INVOICE NUMBER</td><td>{esc(inv.shown_no)}</td></tr>
      <tr><td class="k" style="text-align:left">INVOICE DUE DATE</td><td>{due or "On receipt"}</td></tr>
      <tr><td class="k" style="text-align:left">INVOICE AMOUNT</td><td>{fmt_money(inv.total)}</td></tr>
    </table>
    <div style="display:flex;align-items:center;gap:6px;margin-top:8px">
      <span class="small b">AMOUNT ENCLOSED $</span>
      <span class="digits">{"<i></i>" * 9}</span></div>
    <div class="tiny" style="margin-top:6px"><u>TO AVOID PROCESSING DELAY OR UNNECESSARY PENALTY</u><br>
      - CHECK AMOUNT SHOULD MATCH INVOICE AMOUNT<br>
      - IF PAYING FOR MULTIPLE ITEMS, PROVIDE LIST OF ITEMS AND AMOUNT FOR EACH ITEM</div>
    <div class="small" style="margin-top:6px">{esc(v.ledger_name.upper())}<br>
      PAYMENT PROCESSING CENTER<br>PO BOX {inv.po}<br>{esc(v.city).upper()}, {v.state} {v.zip}</div></td>
  </tr></table>
  <div class="ocr">{fmt_date(inv.shown_date, "MM-DD-YY").replace("-", "")}&nbsp;&nbsp;&nbsp;
    00000{esc(inv.shown_no.replace(" ", ""))}&nbsp;&nbsp;&nbsp;
    {int(inv.total * 100):0>13}</div>
</div>"""


# --- 7. utility — a waste/utility bill: account summary + aging + stub -----

def utility(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    a = v.accent
    items = "".join(
        f'<tr><td>{fmt_date(inv.shown_date, "MM/DD/YYYY")}</td><td>{esc(l.desc)}'
        f'{f" &nbsp;# P/U: {int(l.qty)}" if l.qty > 1 else ""}</td>'
        f'<td class="r">{fmt_qty(l.qty)}</td><td class="r">{fmt_money(l.amount)}</td></tr>'
        for l in inv.lines)
    return f"""<style>
.hd {{ display: flex; justify-content: space-between; }}
.acct {{ display: flex; gap: 18px; font-size: 7.4pt; color: {a}; font-weight: bold; }}
.acct b {{ color: #111; font-size: 9.6pt; font-weight: normal; }}
.sum {{ font-size: 7.4pt; color: {a}; font-weight: bold; letter-spacing: 0.4px;
        margin-top: 8px; }}
.sum table {{ margin-top: 3px; }}
.sum td {{ font-size: 7.8pt; color: #111; font-weight: normal; padding: 0.5px 0; }}
.sum td.r {{ text-align: right; }}
.chip {{ background: {a}; color: #fff; padding: 4px 12px; font-size: 8.4pt; font-weight: bold;
         display: inline-block; }}
.mk {{ font-size: 8.4pt; }} .mk b {{ color: {a}; display: block; }}
.mk i {{ font-style: italic; color: #6b7280; font-size: 7.4pt; }}
.tbl th {{ color: {a}; text-align: left; font-size: 8.4pt; padding: 4px 4px;
           border-bottom: 1px solid #d1d5db; }}
.tbl th.r {{ text-align: right; }}
.tbl td {{ padding: 2px 4px; font-size: 7.8pt; }}
.age th {{ background: #f3f4f6; border: 1px solid #d1d5db; font-size: 7.8pt; padding: 4px; }}
.age th.last {{ background: {a}; color: #fff; }}
.age td {{ border: 1px solid #d1d5db; text-align: center; padding: 4px; font-size: 8.4pt; }}
.cut {{ border-top: 1px dashed #9ca3af; margin: 16px 0 10px; text-align: center;
        font-size: 7pt; color: #9ca3af; letter-spacing: 1px; }}
.bc {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 5.4pt; letter-spacing: -0.5px; }}
.ocr {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 8pt; letter-spacing: 1px;
        text-align: right; margin-top: 14px; }}
</style>
<div class="page">
  <div class="small r" style="margin-bottom:2px">[{page}/{inv.pages}]</div>
  <div class="hd">
    <div style="width:3.3in">{logo_html(v)}
      <div style="margin-top:20px"><div class="mk"><b>Go Paperless!</b>
        <i>It's fast, easy and convenient.</i></div>
        <div class="mk" style="margin-top:12px"><b>Simplify Your Life with AutoPay!</b>
        <i>Enroll and never miss a payment!</i></div>
        <div class="mk" style="margin-top:12px"><b>Enroll Now! &#9654;</b>
        <i>{esc(v.web)} or call {v.phone}</i></div></div></div>
    <div style="width:3.6in">
      <div class="acct"><span>ACCOUNT<br>NUMBER<br><b>TO{inv.po}</b></span>
        <span style="border-left:1px solid #d1d5db;padding-left:18px">ACCESS<br>CODE<br>
          <b>{inv.po}62</b></span></div>
      <div class="sum">ACCOUNT SUMMARY
        <table>
          <tr><td>INVOICE NUMBER</td><td class="r">{esc(inv.shown_no)}</td></tr>
          <tr><td>INVOICE DATE</td><td class="r">{d}</td></tr>
          <tr><td>DUE DATE</td><td class="r">{due or "On receipt"}</td></tr>
          <tr><td>BILLING PERIOD</td><td class="r">{esc(fmt_date(inv.shown_date, "Month YYYY").upper())}</td></tr>
          <tr><td>SERVICE NAME</td><td class="r">{esc(entity_name.split(",")[0].upper())}</td></tr>
          <tr><td>SERVICE ADDRESS</td><td class="r">{esc(prop_of(inv).street.upper())}</td></tr>
        </table></div>
      <div style="margin-top:12px;display:flex;align-items:center;gap:12px">
        <span class="chip">TOTAL AMOUNT DUE</span>
        <b style="font-size:11pt">{fmt_money(inv.total)}</b></div></div>
  </div>
  <table class="tbl" style="margin-top:20px">
    <tr><th>Date</th><th>Description</th><th class="r">Quantity</th><th class="r">Amount</th></tr>
    {items}
  </table>
  <table class="age" style="margin-top:40px">
    <tr><th>0 - 30 Days</th><th>31 - 60 Days</th><th>61 - 90 Days</th><th>90+ Days</th>
        <th class="last">TOTAL AMOUNT DUE</th></tr>
    <tr><td>{fmt_money(inv.total)}</td><td>$0.00</td><td>$0.00</td><td>$0.00</td>
        <td class="b">{fmt_money(inv.total)}</td></tr>
  </table>
  <div class="cut">PLEASE DETACH AND RETURN BOTTOM PORTION WITH YOUR PAYMENT</div>
  <table><tr>
    <td style="width:50%">{logo_html(v)}
      <div class="small" style="margin-top:6px">P.O. Box {inv.po}<br>{esc(v.city)}, {v.state} {v.zip}</div>
      <div class="bc" style="margin-top:10px">ZY80701A 8907 1 MB 0.672<br>7000020484 00.0036.0261 8907/1</div>
      <div class="bc" style="margin-top:6px">|||I|||I||I|I||II||I|II|I||III|I|I||II|I|II|||I||I|</div>
      <div class="small" style="margin-top:8px">{bill_to(inv, entity_name)}</div></td>
    <td><div class="acct"><span style="color:{a}">ACCOUNT<br>NUMBER</span>
        <b style="align-self:end">TO{inv.po}</b></div>
      <table class="small" style="margin-top:8px">
        <tr><td class="b">Invoice Number</td><td class="r">{esc(inv.shown_no)}</td></tr>
        <tr><td class="b">Invoice Date</td><td class="r">{d}</td></tr>
        <tr><td class="b">Due Date for Current Services</td><td class="r">{due or "On receipt"}</td></tr>
      </table>
      <div style="margin-top:8px;display:flex;gap:10px;align-items:center">
        <span class="chip">TOTAL AMOUNT DUE</span><b>{fmt_money(inv.total)}</b></div>
      <div style="margin-top:6px"><span class="chip" style="background:#e5e7eb;color:#374151">
        AMOUNT ENCLOSED</span> <span class="muted">$</span></div>
      <div class="small" style="margin-top:14px">{esc(v.name)}<br>P.O. BOX {inv.po}<br>
        {esc(v.city).upper()}, {v.state} {v.zip}</div></td>
  </tr></table>
  <div class="ocr">0000{int(inv.total * 100):0>9}T{inv.po}{fmt_date(inv.shown_date, "MM/DD/YYYY").replace("/", "")}{esc(inv.shown_no.replace(" ", ""))}</div>
</div>"""


# --- 8. rule_label — vertical-rule label|value block + long notes ----------

def rule_label(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    items = "".join(
        f'<tr><td>{esc(l.desc)}</td><td>{esc(l.desc.split()[0][:8].upper())}</td>'
        f'<td class="r">{int(l.qty)}</td><td class="r">{fmt_money(l.rate)}</td>'
        f'<td class="r">{fmt_money(l.amount)}</td></tr>' for l in inv.lines)
    notes = "".join(f"<p>{esc(line_note(inv, i))} {esc(narrative(inv))}</p>"
                    for i in range(min(2, len(inv.lines))))
    return f"""<style>
.rl td {{ padding: 3px 0; }}
.rl .k {{ text-align: right; padding-right: 10px; font-weight: bold; white-space: nowrap; }}
.rl .v {{ border-left: 1.4px solid #111; padding-left: 10px; font-weight: bold; }}
.rl .big {{ font-size: 13pt; }}
.tbl th {{ text-align: left; padding: 5px 4px; border-bottom: 1px solid #9ca3af;
           font-size: 9pt; }}
.tbl th.r {{ text-align: right; }}
.tbl td {{ padding: 6px 4px; }}
.nt p {{ margin: 0 0 9px; font-size: 8.6pt; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:46%" class="small"><b>{esc(v.ledger_name)}</b><br>{esc(v.street)}<br>
      {esc(v.city)} , {v.state} {v.zip}<br>{v.phone}</td>
    <td class="r">{logo_html(v)}</td>
  </tr></table>
  <div style="margin-top:26px"><b>Bill To</b><br>
    <span class="small">{bill_to(inv, entity_name)}</span></div>
  <div class="c small" style="margin-top:-28px">{esc(v.web.upper())}</div>
  <table style="margin-top:22px"><tr>
    <td style="width:52%"><table class="rl">
      <tr><td class="k big">Invoice No.</td><td class="v big">{esc(inv.shown_no)}</td></tr>
      <tr><td class="k">Customer PO No.</td><td class="v">{inv.po}</td></tr>
      <tr><td class="k">Invoice For</td><td class="v">Planned Maintenance Job<br>
          #{inv.po}143 ({fmt_date(inv.shown_date, "MM/DD/YYYY")})</td></tr>
      <tr><td class="k">Transaction Date</td><td class="v">{d}</td></tr>
      <tr><td class="k">Due Date</td><td class="v">{due or "On receipt"} (Net 30)</td></tr>
    </table></td>
    <td><table class="rl">
      <tr><td class="k">Service Location</td><td class="v" style="font-weight:normal">
        {job_addr(inv)}</td></tr>
    </table></td>
  </tr></table>
  <table class="tbl" style="margin-top:26px">
    <tr><th>Item</th><th>Svc</th><th class="r">Qty</th><th class="r">Unit Price</th>
        <th class="r">Amt</th></tr>{items}
    <tr><td colspan="3"></td><td class="r b">GRAND TOTAL</td>
        <td class="r b">{fmt_money(inv.total)}</td></tr>
  </table>
  <div style="margin-top:22px"><b>Notes</b>
    <div class="nt" style="margin-top:8px">
      <p>{esc(fmt_date(inv.shown_date, "Month YYYY"))} PM</p>
      <p>Technicians: J. Rivas and P. Navarrete Jr &nbsp;&middot;&nbsp; Location:
         {esc(inv.site)} &nbsp;&middot;&nbsp; Date: {fmt_date(inv.shown_date, "MM/DD/YYYY")}</p>
      {notes}</div></div>
</div>"""


# --- 9. qb_grid — QuickBooks: full-height ruled grid -----------------------

def qb_grid(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    items = "".join(
        f'<tr><td class="q">{int(l.qty)}</td><td class="d">{esc(l.desc)}'
        f'{f"<div class=small style=margin-top:5px>{esc(line_note(inv, i))}</div>" if i == 0 else ""}</td>'
        f'<td class="r2">{fmt_money(l.rate, bare=True)}</td>'
        f'<td class="a">{fmt_money(l.amount, bare=True)}</td></tr>'
        for i, l in enumerate(inv.lines))
    return f"""<style>
.page {{ font-family: 'Liberation Serif', 'Times New Roman', serif; font-size: 9.6pt; }}
.ttl {{ font-size: 22pt; font-weight: bold; text-align: right; }}
.dt {{ margin-left: auto; width: 2.2in; }}
.dt td, .dt th {{ border: 1px solid #111; text-align: center; padding: 2px; }}
.dt th {{ font-weight: normal; }}
.bx {{ border: 1px solid #111; height: 1.4in; }}
.bx .hd {{ border-bottom: 1px solid #111; padding: 2px 6px; }}
.bx .bd {{ padding: 4px 6px; font-size: 8.8pt; }}
.strip th, .strip td {{ border: 1px solid #111; text-align: center; padding: 3px; }}
.strip th {{ font-weight: normal; }}
.strip td {{ height: 20px; }}
.grid {{ border: 1px solid #111; border-top: 0; height: 5.2in; }}
.grid th {{ border-bottom: 1px solid #111; border-left: 1px solid #111; padding: 3px;
            font-weight: normal; }}
.grid th:first-child {{ border-left: 0; }}
.grid td {{ padding: 3px 5px; vertical-align: top; }}
.grid .q {{ width: 0.85in; text-align: right; }}
.grid .d {{ border-left: 1px solid #111; }}
.grid .r2 {{ border-left: 1px solid #111; width: 1.1in; text-align: right; }}
.grid .a {{ border-left: 1px solid #111; width: 1.1in; text-align: right; }}
.foot td {{ border: 1px solid #111; padding: 5px 8px; }}
.foot .lab {{ font-size: 13pt; font-weight: bold; }}
.foot .val {{ text-align: right; width: 1.1in; }}
</style>
<div class="page">
  <table><tr>
    <td style="width:56%">{logo_html(v)}
      <div class="c small" style="margin-top:4px">{esc(v.ledger_name)}<br>
        {esc(v.street)}, {esc(v.city)}, {v.state} {v.zip}<br>{v.phone} / {v.lic or "C10# 975850"}</div></td>
    <td><div class="ttl">Invoice</div>
      <table class="dt" style="margin-top:6px">
        <tr><th>Date</th><th>Invoice #</th></tr>
        <tr><td>{d}</td><td>{esc(inv.shown_no)}</td></tr>
      </table></td>
  </tr></table>
  <table style="margin-top:18px"><tr>
    <td style="width:48%"><div class="bx"><div class="hd">Bill To</div>
      <div class="bd">{bill_to(inv, entity_name)}</div></div></td>
    <td style="width:4%"></td>
    <td><div class="bx"><div class="hd">Property</div>
      <div class="bd">{job_addr(inv)}</div></div></td>
  </tr></table>
  <table class="strip" style="margin-top:18px">
    <tr><th>P.O. No.</th><th>S.O. No.</th><th>Rep</th><th>Due Date</th><th>Terms</th>
        <th>Project</th></tr>
    <tr><td>{inv.po}</td><td></td><td>KWA</td><td>{due or "On receipt"}</td><td>Net 30</td>
        <td>{esc(inv.site)}</td></tr>
  </table>
  <table class="grid">
    <tr><th>Quantity</th><th>Description</th><th>Rate</th><th>Amount</th></tr>{items}
  </table>
  <table style="margin-top:0"><tr>
    <td style="width:56%;padding-right:8px"><div class="tiny"><b>Terms and Conditions:</b><br>
      All invoices are due within 30 days of receipt. Customer waives the right to dispute
      any charges not disputed within 30 days of receipt.</div></td>
    <td><table class="foot">
      <tr><td class="lab">Total</td><td class="val">{fmt_money(inv.total)}</td></tr>
      <tr><td class="lab" style="font-size:10.5pt">Payments/Credits</td><td class="val">$0.00</td></tr>
      <tr><td class="lab" style="font-size:10.5pt">Balance Due</td>
          <td class="val">{fmt_money(inv.total)}</td></tr>
    </table></td>
  </tr></table>
  <div class="c small" style="margin-top:10px">{esc(v.ledger_name)}, {esc(v.street)},
    {esc(v.city)} {v.state} {v.zip} / Phone: {v.phone} / {v.lic or "C10#975850"}</div>
</div>"""


# --- 10. preprinted_form — a pre-printed pad, filled in by hand ------------
# Rendered digital then rasterised by the scan path; the tick marks and the
# handwriting font are what sell it.

def preprinted_form(inv: Invoice, entity_name: str, page: int) -> str:
    v, (d, due) = inv.vendor, dates(inv)
    rows = ["DUPLICATE KEYS", "ORIGINAL KEYS", "DEADBOLT (TYPE)", "KNOBSET (TYPE)",
            "LOCKSET (TYPE)", "OTHER"]
    parts = "".join(f'<tr><td class="q"></td><td class="d">{r}</td><td class="p"></td>'
                    f'<td class="am"></td></tr>' for r in rows)
    labour = ["LABOR TO INSTALL/FIX ABOVE", "RE-KEY (CYLINDER COMBINATION CHANGE)",
              "SAFE OPENING/COMBINATION CHANGE", "EMERGENCY/LOCKOUT SERVICE",
              "SERVICE CALL", "OTHER -"]
    # Tick exactly one labour row and write the whole subtotal against it, so the
    # hand-written column adds up to the printed TOTAL. Splitting it across rows
    # invites rounding drift that the amount ladder would have to explain away.
    lab = ""
    for i, r in enumerate(labour):
        tick = '<span class="hand">&#10003;</span>' if i == 0 else ""
        amt = (f'<span class="hand">{fmt_money(inv.subtotal, bare=True)}</span>'
               if i == 0 else "")
        lab += (f'<tr><td class="q">{tick}</td><td class="d">{r}</td><td class="p"></td>'
                f'<td class="am">{amt}</td></tr>')
    return f"""<style>
.page {{ font-family: 'Liberation Sans', Arial, sans-serif; font-size: 8.4pt; }}
.hand {{ font-family: 'DejaVu Serif', serif; font-style: italic; font-size: 11pt;
         color: #1f2937; }}
.crest {{ text-align: center; }}
.crest .nm {{ font-size: 17pt; letter-spacing: 4px; font-weight: normal; }}
.crest .ad {{ font-size: 9.4pt; }}
.sec {{ font-weight: bold; font-size: 8.4pt; border-bottom: 1.2px solid #111; margin-top: 8px; }}
.grid {{ border: 1.2px solid #111; }}
.grid td {{ border: 1px solid #111; padding: 2px 4px; font-size: 6.4pt; height: 20px; }}
.grid td.v {{ font-size: 8.4pt; }}
.tb {{ border: 1.2px solid #111; margin-top: 2px; }}
.tb th {{ border: 1px solid #111; font-size: 6.8pt; padding: 2px; }}
.tb td {{ border: 1px solid #111; padding: 2px 4px; height: 17px; }}
.tb .q {{ width: 8%; text-align: center; }} .tb .d {{ font-weight: bold; font-size: 7.4pt; }}
.tb .p {{ width: 14%; }} .tb .am {{ width: 16%; text-align: right; }}
.tot {{ border: 1.2px solid #111; width: 2.2in; margin-left: auto; }}
.tot td {{ border: 1px solid #111; padding: 2px 6px; font-size: 7.4pt; }}
.tot td.v {{ text-align: right; width: 55%; }}
.warr {{ border: 1.2px solid #111; text-align: center; font-weight: bold; padding: 4px;
         width: 2in; margin: 6px auto 0; text-decoration: underline; }}
</style>
<div class="page">
  <div class="hand" style="position:absolute;top:0.3in;left:0.5in">W/O<br>{inv.po}</div>
  <div style="position:absolute;top:0.42in;right:0.6in;font-size:17pt">{esc(inv.shown_no)}</div>
  <div class="crest" style="margin-top:20px">
    <div class="nm">&#9880; {esc(v.name.upper())}</div>
    <div class="ad">{esc(v.street)}<br>{esc(v.city)}, {v.state} {v.zip}<br>{v.phone}<br>
      {esc(v.web)}</div>
  </div>
  <div style="margin-top:10px"><b>DATE:</b> <span class="hand">{d}</span></div>
  <div class="sec">CUSTOMER DETAILS <span class="hand" style="margin-left:60px">
    {esc(entity_name.split(",")[0])}</span>
    <span style="float:right;font-size:6.8pt">VISA/MASTER CARD/AMERICAN EXPRESS<br>AUTH CODE:</span></div>
  <table class="grid">
    <tr><td style="width:9%">NAME</td><td class="v hand" style="width:33%">Redstone Realty</td>
        <td style="width:9%">PHONE</td><td class="v hand">{v.phone}</td></tr>
    <tr><td>BILLING ADDRESS</td><td class="v"></td><td>SERVICE ADDRESS</td>
        <td class="v hand">{esc(prop_of(inv).street)}</td></tr>
    <tr><td>D.L/I.D NUMBER</td><td class="v"></td><td>ADDITIONAL INFO</td><td class="v"></td></tr>
  </table>
  <div class="sec">PARTS/MATERIALS</div>
  <table class="tb">
    <tr><th class="q">QTY</th><th class="d">DESCRIPTION</th><th class="p">PRICE</th>
        <th class="am">AMOUNT</th></tr>{parts}
  </table>
  <div class="sec">LABOR</div>
  <table class="tb">
    <tr><th class="q">QTY</th><th class="d">DESCRIPTION</th><th class="p">PRICE</th>
        <th class="am">AMOUNT</th></tr>{lab}
  </table>
  <table style="margin-top:6px"><tr>
    <td style="width:56%"><div class="warr">Month warranty</div></td>
    <td><table class="tot">
      <tr><td>SUB TOTAL</td><td class="v hand">{fmt_money(inv.subtotal, bare=True)}</td></tr>
      <tr><td>TAX</td><td class="v hand">{fmt_money(inv.tax, bare=True)}</td></tr>
      <tr><td>TOTAL</td><td class="v hand">{fmt_money(inv.total, bare=True)}</td></tr>
    </table></td>
  </tr></table>
  <div class="tiny" style="margin-top:10px"><b>AUTHORIZATION OF SERVICE</b> / INCIDENTAL DAMAGE
    RELEASE / COMPLETION OF SERVICE<br>
    By signing this invoice I hereby certify that I have given the authority to order the
    service/lock/key/security job as described above to {esc(v.name)} and I agree to pay fully
    for the charges above. I am fully aware of the fact that the estimate has been provided to
    me according to the information provided to the technician and in the event of discovering
    additional problems or complications additional charges may be applied.</div>
  <table style="margin-top:8px" class="tb"><tr>
    <td style="width:38%">Signature <span class="hand" style="font-size:14pt">&#9998;</span></td>
    <td>Name <span class="hand">James Wilson</span></td>
    <td style="width:22%">date <span class="hand">{d}</span></td>
  </tr></table>
</div>"""
