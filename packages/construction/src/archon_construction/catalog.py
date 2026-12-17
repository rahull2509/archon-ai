"""Curated material database and versioned regional price books for ARCHON AI.

Every rate is explicitly tagged with unit, waste factor, material/labor split,
and embodied carbon factor so all calculations are auditable and reproducible.
"""

from __future__ import annotations

from collections.abc import Iterable

from archon_construction.schemas import MaterialSpec, PriceItem, PriceUnit, RegionalPriceBook, TradeCode

# ------------------------------------------------------------------ Material DB

MATERIAL_CATALOG: tuple[MaterialSpec, ...] = (
    MaterialSpec(
        code="01-SITE-PREP",
        name="Site Clearing, Setting Out & Earthwork",
        category="sitework",
        trade=TradeCode.SITEWORK,
        unit=PriceUnit.M2,
        embodied_carbon_kg_per_unit=6.5,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=8.0,
        base_labor_rate_usd=18.0,
        notes="Footprint clearing, grading, and excavation layout.",
    ),
    MaterialSpec(
        code="03-FOUND-CONC",
        name="Reinforced Concrete Strip Footings & Grade Beam (C30)",
        category="concrete",
        trade=TradeCode.SUBSTRUCTURE,
        unit=PriceUnit.M3,
        density_kg_m3=2400.0,
        thermal_conductivity_w_mk=1.75,
        embodied_carbon_kg_per_unit=320.0,
        default_waste_factor_pct=5.0,
        base_material_rate_usd=185.0,
        base_labor_rate_usd=135.0,
        notes="Includes formwork, C30 concrete pour, and 85 kg/m³ rebar allowance.",
    ),
    MaterialSpec(
        code="03-SLAB-CONC",
        name="Reinforced Concrete Floor / Ceiling Slab (C30)",
        category="concrete",
        trade=TradeCode.SUPERSTRUCTURE,
        unit=PriceUnit.M3,
        density_kg_m3=2400.0,
        thermal_conductivity_w_mk=1.75,
        embodied_carbon_kg_per_unit=335.0,
        default_waste_factor_pct=5.0,
        base_material_rate_usd=195.0,
        base_labor_rate_usd=145.0,
        notes="Suspended or on-grade slab including mesh/rebar and power-trowel finish.",
    ),
    MaterialSpec(
        code="03-STRUCT-FRAME",
        name="Structural Concrete Columns, Beams & Staircase Core",
        category="concrete",
        trade=TradeCode.SUPERSTRUCTURE,
        unit=PriceUnit.M3,
        density_kg_m3=2450.0,
        thermal_conductivity_w_mk=1.80,
        embodied_carbon_kg_per_unit=365.0,
        default_waste_factor_pct=5.0,
        base_material_rate_usd=240.0,
        base_labor_rate_usd=195.0,
        notes="Reinforced columns, beams, and cast-in-place stair flights.",
    ),
    MaterialSpec(
        code="04-WALL-EXT",
        name="Exterior Insulated Masonry / Cavity Wall Assembly",
        category="masonry",
        trade=TradeCode.MASONRY_WALLS,
        unit=PriceUnit.M2,
        density_kg_m3=1750.0,
        thermal_conductivity_w_mk=0.32,
        embodied_carbon_kg_per_unit=68.0,
        default_waste_factor_pct=7.0,
        base_material_rate_usd=92.0,
        base_labor_rate_usd=78.0,
        notes="Insulated exterior block/brick wall with weather barrier (net of openings).",
    ),
    MaterialSpec(
        code="04-WALL-INT",
        name="Interior Structural / Masonry Partition Wall",
        category="masonry",
        trade=TradeCode.MASONRY_WALLS,
        unit=PriceUnit.M2,
        density_kg_m3=1600.0,
        thermal_conductivity_w_mk=0.58,
        embodied_carbon_kg_per_unit=42.0,
        default_waste_factor_pct=7.0,
        base_material_rate_usd=54.0,
        base_labor_rate_usd=48.0,
        notes="Standard interior partition wall (net of openings).",
    ),
    MaterialSpec(
        code="04-WALL-PART",
        name="Lightweight Gypsum Stud Partition Wall",
        category="gypsum",
        trade=TradeCode.MASONRY_WALLS,
        unit=PriceUnit.M2,
        density_kg_m3=820.0,
        thermal_conductivity_w_mk=0.22,
        embodied_carbon_kg_per_unit=19.5,
        default_waste_factor_pct=8.0,
        base_material_rate_usd=36.0,
        base_labor_rate_usd=34.0,
        notes="Acoustic insulated metal-stud drywall partition.",
    ),
    MaterialSpec(
        code="07-ROOF-FLAT",
        name="Insulated Flat Roof Deck & Waterproofing Membrane",
        category="insulation",
        trade=TradeCode.ROOFING,
        unit=PriceUnit.M2,
        density_kg_m3=120.0,
        thermal_conductivity_w_mk=0.036,
        embodied_carbon_kg_per_unit=34.0,
        default_waste_factor_pct=8.0,
        base_material_rate_usd=74.0,
        base_labor_rate_usd=56.0,
        notes="Tapered rigid insulation + TPO/EPDM membrane + flashing.",
    ),
    MaterialSpec(
        code="07-ROOF-PITCH",
        name="Pitched Truss Roof Structure, Insulation & Tile/Metal Cladding",
        category="timber",
        trade=TradeCode.ROOFING,
        unit=PriceUnit.M2,
        density_kg_m3=550.0,
        thermal_conductivity_w_mk=0.04,
        embodied_carbon_kg_per_unit=29.0,
        default_waste_factor_pct=10.0,
        base_material_rate_usd=105.0,
        base_labor_rate_usd=85.0,
        notes="Engineered trusses, underlayment, batt insulation, and standing-seam/tile roof.",
    ),
    MaterialSpec(
        code="08-DOOR-EXT",
        name="Insulated Exterior Entry Door Assembly (Frame + Hardware)",
        category="timber",
        trade=TradeCode.OPENINGS,
        unit=PriceUnit.EA,
        embodied_carbon_kg_per_unit=95.0,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=780.0,
        base_labor_rate_usd=260.0,
        notes="Thermally broken exterior door with multipoint lockset.",
    ),
    MaterialSpec(
        code="08-DOOR-INT",
        name="Interior Solid-Core Door Assembly (Frame + Trim + Hardware)",
        category="timber",
        trade=TradeCode.OPENINGS,
        unit=PriceUnit.EA,
        embodied_carbon_kg_per_unit=52.0,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=340.0,
        base_labor_rate_usd=165.0,
        notes="Pre-hung interior door with lever hardware.",
    ),
    MaterialSpec(
        code="08-WIN-OPER",
        name="Double-Glazed Low-E Operable Window (Casement/Sliding/Awning)",
        category="glass",
        trade=TradeCode.OPENINGS,
        unit=PriceUnit.M2,
        thermal_conductivity_w_mk=1.40,
        embodied_carbon_kg_per_unit=115.0,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=365.0,
        base_labor_rate_usd=135.0,
        notes="Thermally broken aluminum/uPVC operable window unit.",
    ),
    MaterialSpec(
        code="08-WIN-FIXED",
        name="Double-Glazed Low-E Fixed Architectural Window",
        category="glass",
        trade=TradeCode.OPENINGS,
        unit=PriceUnit.M2,
        thermal_conductivity_w_mk=1.30,
        embodied_carbon_kg_per_unit=98.0,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=285.0,
        base_labor_rate_usd=110.0,
        notes="Fixed double-glazed unit in perimeter frame.",
    ),
    MaterialSpec(
        code="09-FLOOR-STD",
        name="Engineered Hardwood / Architectural Flooring",
        category="timber",
        trade=TradeCode.FINISHES,
        unit=PriceUnit.M2,
        density_kg_m3=700.0,
        embodied_carbon_kg_per_unit=16.0,
        default_waste_factor_pct=10.0,
        base_material_rate_usd=64.0,
        base_labor_rate_usd=36.0,
        notes="Habitable room flooring with acoustic underlayment and skirting.",
    ),
    MaterialSpec(
        code="09-FLOOR-WET",
        name="Anti-Slip Porcelain Tile & Wet-Area Waterproofing",
        category="tile",
        trade=TradeCode.FINISHES,
        unit=PriceUnit.M2,
        density_kg_m3=2300.0,
        embodied_carbon_kg_per_unit=24.0,
        default_waste_factor_pct=12.0,
        base_material_rate_usd=58.0,
        base_labor_rate_usd=48.0,
        notes="Bathroom, toilet, kitchen, and utility waterproofed ceramic/porcelain floor.",
    ),
    MaterialSpec(
        code="09-WALL-PLAST",
        name="Wall Plaster / Skim Coat & Low-VOC Interior/Exterior Paint",
        category="paint",
        trade=TradeCode.FINISHES,
        unit=PriceUnit.M2,
        embodied_carbon_kg_per_unit=5.2,
        default_waste_factor_pct=8.0,
        base_material_rate_usd=14.0,
        base_labor_rate_usd=21.0,
        notes="Two-coat skim plaster + primer + two finish coats.",
    ),
    MaterialSpec(
        code="09-CEIL-FIN",
        name="Suspended Gypsum Ceiling & Matte Paint Finish",
        category="gypsum",
        trade=TradeCode.FINISHES,
        unit=PriceUnit.M2,
        embodied_carbon_kg_per_unit=11.0,
        default_waste_factor_pct=8.0,
        base_material_rate_usd=24.0,
        base_labor_rate_usd=26.0,
        notes="Plasterboard ceiling soffit taped, jointed, and painted.",
    ),
    MaterialSpec(
        code="22-MEP-WET",
        name="Plumbing Rough-In, Sanitary Ware & Wet-Room Fixtures",
        category="mep",
        trade=TradeCode.MEP,
        unit=PriceUnit.POINT,
        embodied_carbon_kg_per_unit=280.0,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=1850.0,
        base_labor_rate_usd=1450.0,
        notes="Per wet room (bathroom, toilet, kitchen, utility) supply, waste & fixtures.",
    ),
    MaterialSpec(
        code="26-MEP-ELEC",
        name="Electrical Distribution, Lighting & HVAC Allowance",
        category="mep",
        trade=TradeCode.MEP,
        unit=PriceUnit.M2,
        embodied_carbon_kg_per_unit=28.0,
        default_waste_factor_pct=0.0,
        base_material_rate_usd=95.0,
        base_labor_rate_usd=85.0,
        notes="Distribution board, conduit, lighting circuits, and residential HVAC allowance.",
    ),
)

MATERIAL_BY_CODE: dict[str, MaterialSpec] = {m.code: m for m in MATERIAL_CATALOG}


# ---------------------------------------------------------- Regional Price Books


def _build_builtin_book(
    *,
    code: str,
    name: str,
    region_code: str,
    currency: str,
    fx_per_usd: float,
    material_multiplier: float,
    labor_multiplier: float,
    overhead_pct: float = 10.0,
    contingency_pct: float = 8.0,
) -> RegionalPriceBook:
    items: dict[str, PriceItem] = {}
    for spec in MATERIAL_CATALOG:
        mat_rate = round(spec.base_material_rate_usd * fx_per_usd * material_multiplier, 2)
        lab_rate = round(spec.base_labor_rate_usd * fx_per_usd * labor_multiplier, 2)
        items[spec.code] = PriceItem(
            item_code=spec.code,
            trade=spec.trade,
            description=spec.name,
            unit=spec.unit,
            material_rate=mat_rate,
            labor_rate=lab_rate,
            waste_factor_pct=spec.default_waste_factor_pct,
            embodied_carbon_kg_per_unit=spec.embodied_carbon_kg_per_unit,
        )
    return RegionalPriceBook(
        code=code,
        name=name,
        region_code=region_code,
        currency=currency,
        version="2026.1",
        source="builtin",
        fx_per_usd=fx_per_usd,
        material_multiplier=material_multiplier,
        labor_multiplier=labor_multiplier,
        default_overhead_pct=overhead_pct,
        default_contingency_pct=contingency_pct,
        items=items,
    )


BUILTIN_PRICE_BOOKS: dict[str, RegionalPriceBook] = {
    pb.code: pb
    for pb in (
        _build_builtin_book(
            code="US-NAT",
            name="United States — National Average (2026)",
            region_code="US-NAT",
            currency="USD",
            fx_per_usd=1.0,
            material_multiplier=1.0,
            labor_multiplier=1.0,
        ),
        _build_builtin_book(
            code="US-CA",
            name="United States — California Coastal (2026)",
            region_code="US-CA",
            currency="USD",
            fx_per_usd=1.0,
            material_multiplier=1.18,
            labor_multiplier=1.35,
            overhead_pct=12.0,
            contingency_pct=10.0,
        ),
        _build_builtin_book(
            code="EU-DE",
            name="Germany — DACH Standard (2026)",
            region_code="EU-DE",
            currency="EUR",
            fx_per_usd=0.92,
            material_multiplier=1.08,
            labor_multiplier=1.15,
            overhead_pct=11.0,
            contingency_pct=8.0,
        ),
        _build_builtin_book(
            code="UK-LON",
            name="United Kingdom — Greater London (2026)",
            region_code="UK-LON",
            currency="GBP",
            fx_per_usd=0.79,
            material_multiplier=1.12,
            labor_multiplier=1.24,
            overhead_pct=11.0,
            contingency_pct=9.0,
        ),
        _build_builtin_book(
            code="IN-BLR",
            name="India — Bengaluru Metro (2026)",
            region_code="IN-BLR",
            currency="INR",
            fx_per_usd=84.0,
            material_multiplier=0.52,
            labor_multiplier=0.28,
            overhead_pct=10.0,
            contingency_pct=7.5,
        ),
        _build_builtin_book(
            code="AE-DXB",
            name="UAE — Dubai Metro (2026)",
            region_code="AE-DXB",
            currency="AED",
            fx_per_usd=3.67,
            material_multiplier=0.92,
            labor_multiplier=0.62,
            overhead_pct=10.0,
            contingency_pct=8.0,
        ),
    )
}


def list_material_catalog(
    *,
    category: str | None = None,
    trade: TradeCode | None = None,
    query: str | None = None,
) -> list[MaterialSpec]:
    """Filter the curated material database deterministically."""
    q = (query or "").strip().lower()
    results: list[MaterialSpec] = []
    for item in MATERIAL_CATALOG:
        if category and item.category.lower() != category.lower():
            continue
        if trade and item.trade != trade:
            continue
        if q and q not in item.name.lower() and q not in item.code.lower() and q not in item.notes.lower():
            continue
        results.append(item)
    return results


def get_builtin_price_book(code: str = "US-NAT") -> RegionalPriceBook:
    """Fetch a built-in regional price book by code, failing explicitly if unknown."""
    key = code.strip().upper()
    if key not in BUILTIN_PRICE_BOOKS:
        known = ", ".join(sorted(BUILTIN_PRICE_BOOKS))
        raise KeyError(f"Unknown built-in price book {code!r}. Available: {known}")
    return BUILTIN_PRICE_BOOKS[key]


def build_custom_price_book(
    *,
    code: str,
    name: str,
    region_code: str,
    currency: str,
    version: str = "1.0",
    base_region_code: str = "US-NAT",
    material_multiplier: float = 1.0,
    labor_multiplier: float = 1.0,
    overhead_pct: float = 10.0,
    contingency_pct: float = 8.0,
    overrides: Iterable[PriceItem] = (),
) -> RegionalPriceBook:
    """Construct a tenant custom price book starting from a built-in regional baseline."""
    base = get_builtin_price_book(base_region_code)
    items: dict[str, PriceItem] = {}
    for item_code, base_item in base.items.items():
        items[item_code] = PriceItem(
            item_code=base_item.item_code,
            trade=base_item.trade,
            description=base_item.description,
            unit=base_item.unit,
            material_rate=round(base_item.material_rate * material_multiplier, 2),
            labor_rate=round(base_item.labor_rate * labor_multiplier, 2),
            waste_factor_pct=base_item.waste_factor_pct,
            embodied_carbon_kg_per_unit=base_item.embodied_carbon_kg_per_unit,
        )
    for ov in overrides:
        items[ov.item_code] = ov
    return RegionalPriceBook(
        code=code,
        name=name,
        region_code=region_code,
        currency=currency.upper(),
        version=version,
        source="organization",
        fx_per_usd=base.fx_per_usd,
        material_multiplier=material_multiplier,
        labor_multiplier=labor_multiplier,
        default_overhead_pct=overhead_pct,
        default_contingency_pct=contingency_pct,
        items=items,
    )
