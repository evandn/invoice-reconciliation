"""Synthetic cast for the demo batch: entities, properties, vendors, accounts.

Every name, code, address, phone and amount here is invented. Nothing is copied
from the real corpus in ``invoices/`` — only its *shapes* are reproduced:

* payee code   = 3 letters + 3 digits, space-padded to 12 (ledger stores the pad)
* property     = entity(3) + state(2) + city(3), lowercase
* expense acct = ``#####-### Description``
* phones use the 555 fiction range; streets are invented.

Vendor-identity quirks (spec §A.5) are modelled by ``ledger_name`` differing from
the name printed on the PDF: legal-vs-trade splits and dangling ``dba``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BATCH_DATE = "08182026"  # outside the real corpus range (04012026–07072026)


@dataclass(frozen=True)
class Entity:
    code: str  # 3-letter folder code, uppercase
    name: str  # billed party printed on invoices


@dataclass(frozen=True)
class Property:
    token: str  # entity(3)+state(2)+city(3), lowercase — ledger column G
    entity: str
    street: str  # ledger column A (Location); may be ""
    city: str  # ledger column B
    state: str  # ledger column C
    zip: str
    site: str  # human site name printed as the job address


@dataclass(frozen=True)
class Vendor:
    code: str  # payee code, unpadded
    name: str  # what the PDF prints
    ledger_name: str  # what column E holds (may legitimately differ)
    trade: str
    street: str
    city: str
    state: str
    zip: str
    phone: str
    web: str
    template: str  # HTML archetype
    accent: str  # brand colour
    date_format: str  # spec §A.1 family
    account: str  # expense account
    # badge | mark | seal | heavy | crest | chrome | bug | image
    # (image ⇒ the name is rendered as a raster wordmark, absent from the text layer)
    logo: str = "badge"
    tagline: str = ""
    lic: str = ""


# --- Entities: five property owners, one folder each -----------------------

ENTITIES: tuple[Entity, ...] = (
    Entity("NOR", "Northwind Retail Group, LLC"),
    Entity("CST", "Coastline Property Holdings, Inc."),
    Entity("VER", "Verdant Communities, LLC"),
    Entity("MPL", "Maplewood Estates, LP"),
    Entity("KWD", "Kingswood Partners, LLC"),
)

# The managing agent every invoice is billed care-of — mirrors the corpus habit
# of a `c/o` block naming a company that is NOT the vendor (spec §A.7).
MANAGING_AGENT = "Redstone Realty Partners, Inc."
AGENT_ADDR = ("1820 Camino Vista Dr, Suite 410", "Colton, CA 92324", "ap@redstonerealty.example")

PROPERTIES: tuple[Property, ...] = (
    # NOR
    Property("norazphx", "NOR", "4820 N Central Ave", "Phoenix", "AZ", "85012", "Northwind Central"),
    Property("noraztem", "NOR", "1330 W Rio Salado Pkwy", "Tempe", "AZ", "85281", "Northwind Riverside"),
    Property("norazmes", "NOR", "6455 E Southern Ave", "Mesa", "AZ", "85206", "Northwind Superstition"),
    Property("norcasac", "NOR", "2775 Arden Way", "Sacramento", "CA", "95825", "Northwind Arden"),
    # CST
    Property("cstnvlas", "CST", "3900 S Rainbow Blvd", "Las Vegas", "NV", "89103", "Coastline Rainbow"),
    Property("cstnvhen", "CST", "1240 W Sunset Rd", "Henderson", "NV", "89014", "Coastline Sunset"),
    Property("cstcalgb", "CST", "2100 E Willow St", "Long Beach", "CA", "90806", "Coastline Willow"),
    # VER
    Property("verutslc", "VER", "850 S State St", "Salt Lake City", "UT", "84111", "Verdant Downtown"),
    Property("verutdra", "VER", "950 E Pioneer Rd", "Draper", "UT", "84020", "Verdant Pioneer"),
    Property("verutsan", "VER", "9500 S 700 E", "Sandy", "UT", "84070", "Verdant Sandy"),
    # MPL
    Property("mplcoden", "MPL", "7700 E Arapahoe Rd", "Denver", "CO", "80112", "Maplewood Arapahoe"),
    Property("mplcobou", "MPL", "3000 Pearl Pkwy", "Boulder", "CO", "80301", "Maplewood Pearl"),
    Property("mpltxaus", "MPL", "1100 Congress Ave", "Austin", "TX", "78701", "Maplewood Congress"),
    # KWD
    Property("kwdtxdal", "KWD", "4100 Maple Ave", "Dallas", "TX", "75219", "Kingswood Maple"),
    Property("kwdilchi", "KWD", "2200 N Clybourn Ave", "Chicago", "IL", "60614", "Kingswood Clybourn"),
)

PROPS_BY_ENTITY: dict[str, list[Property]] = {}
for _p in PROPERTIES:
    PROPS_BY_ENTITY.setdefault(_p.entity, []).append(_p)

PROP_BY_TOKEN: dict[str, Property] = {p.token: p for p in PROPERTIES}


# --- Vendors ---------------------------------------------------------------
# Three axes are deliberately spread so no two invoices look alike:
#   `template`    — one of the 20 layouts in templates.TEMPLATES
#   `logo`        — badge | mark | seal | heavy | crest | chrome | bug | image
#   `date_format` — covers all nine §A.1 families
# `logo="image"` makes the wordmark raster-only (the OCR-from-logo case); it is
# paired with `saas_card`, whose address block prints no company name, so the
# vendor's identity exists nowhere in the text layer.

VENDORS: tuple[Vendor, ...] = (
    Vendor("sie001", "Sierra Peak Mechanical", "Sierra Peak Mechanical, Inc.", "HVAC",
           "3410 W Osborn Rd", "Phoenix", "AZ", "85017", "(602) 555-0142",
           "sierrapeakmech.example", "saas_card", "#16a34a", "Mon D, YYYY",
           "71305-000 HVAC Maintenance-Other", logo="badge",
           tagline="HEATING | COOLING | CONTROLS", lic="ROC 555142"),
    Vendor("cop002", "Copper State Plumbing & Service, LLC", "Copper State Plumbing & Service, LLC",
           "Plumbing", "8850 E Bella Vista Rd", "Tempe", "AZ", "85284", "(480) 555-0138",
           "dispatch@copperstateaz.example", "word_form", "#c8102e", "M/D/YYYY",
           "71310-000 Plumbing Repairs", logo="bug", lic="520876"),
    # Raster wordmark + a layout whose address block prints no company name: the
    # vendor exists only as pixels, so OCR must read it (spec §A.5 / T22).
    # The ledger name must stay a token-superset the wordmark can satisfy —
    # aliases are {'ironwood grounds', 'ironwood grounds dba'} and the logo prints
    # "IRONWOOD GROUNDS". A longer ledger name yields a 3-token alias the 2-token
    # wordmark cannot match, silently degrading the fixture to a vendor soft flag.
    Vendor("iro003", "Ironwood Grounds", "Ironwood Grounds LLC dba", "Landscaping",
           "1275 S Alma School Rd", "Mesa", "AZ", "85210", "(480) 555-0176",
           "ironwoodgrounds.example", "saas_card", "#b3282d", "M/D/YYYY",
           "71320-000 Landscaping-Grounds", logo="image"),
    Vendor("sum005", "Summit Ridge Fire Systems, LLC", "Summit Ridge Fire Systems, LLC",
           "Fire protection", "2620 Western Ave", "Las Vegas", "NV", "89109", "(702) 555-0193",
           "billing@summitridgefire.example", "corp_blue", "#1d4ed8", "MM-DD-YY",
           "71325-000 Fire & Life Safety", logo="mark", lic="NSCB 555193"),
    Vendor("blu006", "Blue Mesa Elevator Services", "Blue Mesa Elevator Services", "Elevator",
           "455 W 9000 S", "Sandy", "UT", "84070", "(801) 555-0164",
           "bluemesaelevator.example", "rule_label", "#1f3a5f", "DD-Mon-YYYY",
           "71330-000 Elevator Maintenance", logo="badge"),
    # The managing agent: multi-property statements, subset billing, credit memo.
    Vendor("red007", "Redstone Realty Partners", "Redstone Realty Partners, Inc.",
           "Property management", "1820 Camino Vista Dr", "Colton", "CA", "92324",
           "(909) 555-0110", "ap@redstonerealty.example", "serif_box", "#65a30d", "M/D/YYYY",
           "71385-000 General Building R&M", logo="mark"),
    # Ledger holds the legal entity; the PDF prints the trade name only — fuzzy ≈ 0
    # on a perfectly correct invoice. Vendor is a soft flag, never a mismatch.
    Vendor("cac008", "Cactus Bloom Pest Solutions", "Kirkwood Enterprises, Inc.", "Pest control",
           "4120 E Speedway Blvd", "Tucson", "AZ", "85712", "(520) 555-0129",
           "cactusbloompest.example", "checkbox_form", "#15803d", "YYYY-MM-DD",
           "71340-000 Pest Control", logo="bug",
           tagline="professional pest management"),
    Vendor("vis009", "Vista Glass & Mirror", "Vista Glass & Mirror", "Glass",
           "770 E Pioneer Rd", "Draper", "UT", "84020", "(801) 555-0155",
           "vistaglassut.example", "qb_grid", "#0e7490", "M-D-YY",
           "71350-000 Glass & Window Repair", logo="badge"),
    Vendor("des010", "Desert Star Electric", "Desert Star Electric", "Electrical",
           "1590 W Warm Springs Rd", "Henderson", "NV", "89014", "(702) 555-0187",
           "desertstarelectric.example", "center_logo", "#1e3a8a", "Month D, YYYY",
           "71315-000 Electrical Repairs", logo="mark", lic="NV C-2 555187"),
    Vendor("pin011", "Pinnacle Ridge Roofing", "Pinnacle Ridge Roofing Co.", "Roofing",
           "8800 S 500 W", "Sandy", "UT", "84070", "(801) 555-0171",
           "pinnacleridgeroof.example", "chrome_gray", "#7c2d12", "MM/DD/YYYY",
           "71335-000 Roof Repairs", logo="chrome"),
    # Bills a flat monthly fee with no day printed — month-level match only.
    Vendor("cas012", "Cascade Janitorial Group", "Cascade Janitorial Group", "Janitorial",
           "2775 Northgate Blvd", "Sacramento", "CA", "95833", "(916) 555-0148",
           "cascadejanitorial.example", "mono_form", "#166534", "Month YYYY",
           "71345-000 Janitorial Services", logo="badge"),
    Vendor("loc013", "Lockworks Security Systems", "Lockworks Security Systems", "Locksmith",
           "640 Kietzke Ln", "Reno", "NV", "89502", "(775) 555-0117",
           "lockworksnv.example", "mono_form", "#475569", "M-D-YY",
           "71380-000 Doors & Locks", logo="crest"),
    Vendor("gra014", "Granite Trail Paving", "Granite Trail Paving", "Paving",
           "1450 N University Ave", "Provo", "UT", "84604", "(801) 555-0166",
           "granitetrailpaving.example", "fax_scan", "#374151", "M/D/YYYY",
           "71355-000 Parking Lot Maintenance", logo="heavy", tagline="PAVING & SEALCOATING"),
    Vendor("asp015", "Aspen Grove Tree Care", "Aspen Grove Tree Care", "Tree service",
           "3000 Pearl Pkwy", "Boulder", "CO", "80301", "(303) 555-0182",
           "aspengrovetree.example", "word_form", "#15803d", "Mon D, YYYY",
           "71320-000 Landscaping-Grounds", logo="bug", lic="CO 555182"),
    Vendor("har016", "Harborview Waste Services", "Harborview Waste Services", "Waste",
           "2100 E Willow St", "Long Beach", "CA", "90806", "(562) 555-0135",
           "harborviewwaste.example", "utility", "#e11d48", "M/D/YYYY",
           "71360-000 Waste Removal", logo="mark",
           tagline="Waste Collection, Recycling & Disposal"),
    Vendor("tra017", "Trailhead Signage Co.", "Trailhead Signage Co.", "Signage",
           "1100 Congress Ave", "Austin", "TX", "78701", "(512) 555-0159",
           "trailheadsignage.example", "panel", "#0284c7", "M/D/YYYY",
           "71370-000 Signage", logo="badge"),
    Vendor("sil018", "Silver Fork Pool Service", "Silver Fork Pool Service", "Pool",
           "7350 E Shea Blvd", "Scottsdale", "AZ", "85260", "(480) 555-0123",
           "silverforkpool.example", "aging", "#0891b2", "M/D/YYYY",
           "71375-000 Pool Maintenance", logo="mark"),
    Vendor("nor019", "Northgate Overhead Doors", "Northgate Overhead Doors", "Doors",
           "1980 Wall Ave", "Ogden", "UT", "84401", "(801) 555-0198",
           "northgatedoors.example", "seal_serif", "#1e40af", "M/D/YYYY",
           "71380-000 Doors & Locks", logo="seal"),
    Vendor("mer020", "Meridian Controls Group", "Meridian Controls Group", "HVAC controls",
           "2050 W Chandler Blvd", "Chandler", "AZ", "85224", "(480) 555-0145",
           "meridiancontrols.example", "restoration", "#0f766e", "M/D/YYYY",
           "71305-000 HVAC Maintenance-Other", logo="badge"),
    Vendor("pon021", "Ponderosa Fence Co.", "Ponderosa Fence Co.", "Fencing",
           "2200 E Route 66", "Flagstaff", "AZ", "86004", "(928) 555-0173",
           "ponderosafence.example", "vertical_remit", "#78350f", "M/D/YYYY",
           "71385-000 General Building R&M", logo="crest"),
    Vendor("lak022", "Lakeshore Window Cleaning", "Lakeshore Window Cleaning", "Windows",
           "2200 N Clybourn Ave", "Chicago", "IL", "60614", "(312) 555-0161",
           "lakeshorewindow.example", "saas_card", "#0284c7", "M/D/YYYY",
           "71350-000 Glass & Window Repair", logo="mark"),
    Vendor("foo023", "Foothill Asphalt & Seal", "Foothill Asphalt & Seal", "Paving",
           "1225 N Main St", "Layton", "UT", "84041", "(801) 555-0192",
           "foothillasphalt.example", "cover_sheet", "#57534e", "M/D/YYYY",
           "71355-000 Parking Lot Maintenance", logo="badge"),
    Vendor("cob024", "Cobalt Air Filtration", "Cobalt Air Filtration", "HVAC",
           "1455 W Guadalupe Rd", "Gilbert", "AZ", "85233", "(480) 555-0107",
           "cobaltair.example", "corp_blue", "#0369a1", "M/D/YYYY",
           "71305-000 HVAC Maintenance-Other", logo="mark"),
    Vendor("wil025", "Willow Creek Irrigation", "Willow Creek Irrigation", "Irrigation",
           "9200 W Peoria Ave", "Peoria", "AZ", "85345", "(623) 555-0184",
           "willowcreekirr.example", "qb_grid", "#047857", "M/D/YYYY",
           "71390-000 Irrigation", logo="badge"),
    Vendor("bea026", "Beacon Alarm & Monitoring", "Beacon Alarm & Monitoring", "Security",
           "4275 S Valley View Blvd", "Las Vegas", "NV", "89103", "(702) 555-0150",
           "beaconalarm.example", "vertical_remit", "#1d4ed8", "M/D/YYYY",
           "71365-000 Security & Alarm", logo="crest"),
    Vendor("tim027", "Timberline Carpentry", "Timberline Carpentry", "Carpentry",
           "1601 NE 3rd St", "Bend", "OR", "97701", "(541) 555-0126",
           "timberlinecarp.example", "rule_label", "#92400e", "M/D/YYYY",
           "71385-000 General Building R&M", logo="badge"),
    Vendor("sto028", "Stonebridge Concrete", "Stonebridge Concrete", "Concrete",
           "7700 E Arapahoe Rd", "Denver", "CO", "80112", "(303) 555-0139",
           "stonebridgeconcrete.example", "center_logo", "#1f2937", "M/D/YYYY",
           "71395-000 Concrete & Masonry", logo="mark"),
    Vendor("rid029", "Ridgeway Uniform Supply", "Ridgeway Uniform Supply", "Uniforms",
           "4100 Maple Ave", "Dallas", "TX", "75219", "(214) 555-0111",
           "ridgewayuniform.example", "utility", "#7c3aed", "M/D/YYYY",
           "71400-000 Uniforms & Supplies", logo="badge",
           tagline="Uniform Rental & Facility Services"),
    # Both of this vendor's invoices are scans: a pre-printed pad filled in by
    # hand is the most convincing thing to put through the rasteriser.
    Vendor("cle030", "Clearwater Backflow Testing", "Clearwater Backflow Testing", "Backflow",
           "1275 S Alma School Rd", "Mesa", "AZ", "85210", "(480) 555-0179",
           "clearwaterbackflow.example", "preprinted_form", "#0e7490", "M/D/YYYY",
           "71310-000 Plumbing Repairs", logo="crest"),
    Vendor("jun031", "Juniper Pressure Washing", "Juniper Pressure Washing", "Pressure washing",
           "3900 S Rainbow Blvd", "Las Vegas", "NV", "89103", "(702) 555-0168",
           "juniperpressure.example", "panel", "#4d7c0f", "M/D/YYYY",
           "71385-000 General Building R&M", logo="bug"),
    # A public agency: the elevator-inspection fee. Marisol County is fictional.
    # Its form prints `Conveyance Nbr` and `Inspect Date` — both anti-labels that
    # must lose to `Invoice Nbr` and `Date`.
    Vendor("mar032", "Marisol County Elevator Safety", "Marisol County Elevator Safety Division",
           "Elevator inspection", "7575 Metropolitan Dr, Suite 203", "San Marcos", "CA", "92108",
           "(760) 555-0104", "elevatorsafety.marisol.example", "gov_stub", "#1f2937",
           "MM/DD/YYYY", "71330-000 Elevator Maintenance", logo="seal"),
)

VENDOR_BY_CODE: dict[str, Vendor] = {v.code: v for v in VENDORS}


# --- Line-item catalogue, keyed by trade -----------------------------------
# (description, unit price). Amounts are invented; the shapes (labour rates,
# trip charges, quarterly service) mirror ordinary trade billing.

LINE_ITEMS: dict[str, list[tuple[str, float]]] = {
    "HVAC": [
        ("Quarterly filter change and belt inspection", 285.00),
        ("RTU service call - unit not cooling", 340.00),
        ("Condenser coil cleaning, roof units 1-4", 465.00),
        ("Replace capacitor, 45/5 MFD dual run", 128.50),
        ("Refrigerant charge, R-410A (4 lbs)", 212.00),
        ("Service technician labour, standard rate", 145.00),
    ],
    "Plumbing": [
        ("Commercial diagnosis - main line camera", 375.00),
        ("Hydro-jetting, 100 ft main line", 640.00),
        ("Replace wax ring and reset toilet", 185.00),
        ("Water heater flush and anode inspection", 240.00),
        ("Emergency after-hours call-out", 295.00),
        ("Backflow repair kit and labour", 410.00),
    ],
    "Landscaping": [
        ("Weekly grounds maintenance - mow, edge, blow", 480.00),
        ("Pre-emergent application, turf and beds", 265.00),
        ("Shrub trimming and debris haul-off", 355.00),
        ("Irrigation head replacement (12 heads)", 288.00),
        ("Seasonal colour rotation", 520.00),
    ],
    "Fire protection": [
        ("Annual fire sprinkler inspection", 675.00),
        ("Extinguisher recharge and tagging (14 units)", 322.00),
        ("Fire alarm panel monitoring - quarterly", 195.00),
        ("Backflow assembly certification", 245.00),
        ("Deficiency repair - replace sprinkler head", 168.00),
    ],
    "Elevator": [
        ("Monthly preventive maintenance - car 1", 425.00),
        ("Monthly preventive maintenance - car 2", 425.00),
        ("Door operator adjustment and roller replacement", 610.00),
        ("Annual load test and certification", 890.00),
    ],
    "Elevator inspection": [
        ("Conveyance inspection fee - passenger unit", 125.00),
        ("Reinspection fee - deficiency follow-up", 95.00),
    ],
    "Property management": [
        ("Monthly management fee", 595.00),
        ("Common area repair coordination", 595.00),
    ],
    "Pest control": [
        ("Monthly interior and exterior pest service", 165.00),
        ("Rodent station inspection and rebait", 145.00),
        ("German roach treatment - kitchen", 285.00),
    ],
    "Glass": [
        ("Replace tempered storefront panel 46x84", 985.00),
        ("Re-glaze window, insulated unit", 445.00),
        ("Board-up service, after hours", 320.00),
        ("Mirror replacement, restroom", 190.00),
    ],
    "Electrical": [
        ("Parking lot pole light - replace ballast", 385.00),
        ("Troubleshoot circuit, panel B", 265.00),
        ("Install GFCI receptacles (6)", 342.00),
        ("Exit sign battery replacement (9 units)", 288.00),
        ("Electrician labour, standard rate", 155.00),
    ],
    "Roofing": [
        ("Roof leak repair - patch TPO seam", 1240.00),
        ("Semi-annual roof inspection and drain clearing", 585.00),
        ("Replace pitch pans, HVAC curbs", 760.00),
        ("Emergency tarp and dry-in", 950.00),
    ],
    "Janitorial": [
        ("Monthly janitorial service - common areas", 2450.00),
        ("Day porter service", 1180.00),
    ],
    "Locksmith": [
        ("Rekey suite entry, 4 cylinders", 245.00),
        ("Replace mortise lock, main entry", 385.00),
        ("Panic bar adjustment", 165.00),
        ("Key cutting and stamping (18)", 126.00),
    ],
    "Paving": [
        ("Crack seal, parking areas A and B", 1875.00),
        ("Asphalt patch, 220 sq ft", 2340.00),
        ("Restripe stalls and ADA markings", 1420.00),
        ("Seal coat application", 3180.00),
    ],
    "Tree service": [
        ("Crown thinning, 6 mature ash", 1450.00),
        ("Stump grinding and haul-off", 675.00),
        ("Storm damage limb removal", 890.00),
        ("Deep root fertilisation", 420.00),
    ],
    "Waste": [
        ("Monthly compactor service", 1285.00),
        ("Bulk pickup - abandoned furniture", 385.00),
        ("Recycling container rental", 245.00),
    ],
    "Signage": [
        ("Monument sign LED retrofit", 2280.00),
        ("Replace suite panel, tenant change", 465.00),
        ("Vinyl door lettering (3 suites)", 285.00),
    ],
    "Pool": [
        ("Monthly pool service and chemicals", 385.00),
        ("Pump seal replacement", 465.00),
        ("Filter media change", 340.00),
    ],
    "Doors": [
        ("Overhead door spring replacement", 685.00),
        ("Dock leveller repair", 940.00),
        ("Automatic door sensor alignment", 320.00),
    ],
    "HVAC controls": [
        ("BAS controller replacement, AHU-2", 1680.00),
        ("Thermostat programming, 14 zones", 720.00),
        ("Annual controls service agreement", 1450.00),
    ],
    "Fencing": [
        ("Repair wrought iron fence, 40 lf", 985.00),
        ("Gate operator service call", 445.00),
        ("Replace damaged panels (3)", 720.00),
    ],
    "Windows": [
        ("Exterior window cleaning, 3 storeys", 1650.00),
        ("Interior glass and partition cleaning", 780.00),
    ],
    "Irrigation": [
        ("Controller replacement, 12 station", 845.00),
        ("Mainline break repair", 620.00),
        ("Backflow winterisation", 285.00),
    ],
    "Security": [
        ("Alarm monitoring - quarterly", 285.00),
        ("Camera replacement, dome 4MP (2)", 940.00),
        ("Access control panel battery", 165.00),
    ],
    "Carpentry": [
        ("Repair suite door frame and casing", 585.00),
        ("Install ADA handrail, stair 2", 745.00),
        ("Drywall patch and paint, corridor", 490.00),
    ],
    "Concrete": [
        ("Sidewalk trip-hazard grinding", 880.00),
        ("Replace curb section, 18 lf", 1560.00),
        ("Bollard install and paint (4)", 1120.00),
    ],
    "Uniforms": [
        ("Weekly uniform rental and laundering", 285.00),
        ("Floor mat service", 165.00),
    ],
    "Backflow": [
        ("Annual backflow test and certification", 185.00),
        ("Repair kit installation, 2 in RP", 425.00),
    ],
    "Pressure washing": [
        ("Sidewalk and entry pressure wash", 685.00),
        ("Dumpster enclosure degrease", 340.00),
        ("Parking garage deck wash, level 1", 1450.00),
    ],
}


def padded_code(code: str) -> str:
    """Payee codes are stored space-padded to 12 characters (spec §3.2)."""
    return code.ljust(12)
