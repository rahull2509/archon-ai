"""Service layer for Phase 7 Construction Engine (price books, BOQ estimates, VE, CPM schedules)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import BadRequestError, ConflictError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.construction.models import (
    EstimateRecord,
    PriceBookRecord,
    PriceItemRecord,
    ScheduleRecord,
)
from archon_api.modules.construction.schemas import (
    CreateEstimateRequest,
    CreatePriceBookRequest,
    EstimateRecordResponse,
    PriceBookSummaryDTO,
    ScheduleRecordResponse,
)
from archon_api.modules.design.models import DesignModel
from archon_api.modules.tenancy.api import OrgPrincipal, ProjectPrincipal
from archon_cbm import BuildingModel
from archon_construction import (
    BUILTIN_PRICE_BOOKS,
    CostEstimateReport,
    PriceItem,
    PriceUnit,
    RegionalPriceBook,
    TradeCode,
    build_custom_price_book,
    compute_qto_and_boq,
    estimate_construction_cost,
    export_boq_csv,
    generate_construction_schedule,
    get_builtin_price_book,
    list_material_catalog,
    optimize_budget,
)


async def _load_model_doc(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> tuple[BuildingModel, int, str]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.project_id == principal.project_id,
                DesignModel.org_id == org_id,
            )
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
        return BuildingModel.model_validate(dm.document), dm.head_revision, dm.content_hash


async def _resolve_price_book(
    factory: async_sessionmaker[AsyncSession],
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    region_code: str,
    price_book_id: uuid.UUID | None,
) -> RegionalPriceBook:
    if price_book_id is None:
        try:
            return get_builtin_price_book(region_code)
        except KeyError as exc:
            raise BadRequestError(str(exc), code="INVALID_REGION_CODE") from exc

    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        pb = await session.scalar(
            select(PriceBookRecord).where(
                PriceBookRecord.id == price_book_id,
                PriceBookRecord.org_id == org_id,
            )
        )
        if pb is None:
            raise NotFoundError("Price book not found.", code="PRICE_BOOK_NOT_FOUND")
        item_rows = (
            await session.scalars(
                select(PriceItemRecord).where(
                    PriceItemRecord.price_book_id == pb.id,
                    PriceItemRecord.org_id == org_id,
                )
            )
        ).all()
        overrides = [
            PriceItem(
                item_code=r.item_code,
                trade=TradeCode(r.trade),
                description=r.description,
                unit=PriceUnit(r.unit),
                material_rate=float(r.material_rate),
                labor_rate=float(r.labor_rate),
                waste_factor_pct=r.waste_factor_pct,
                embodied_carbon_kg_per_unit=r.embodied_carbon_kg_per_unit,
            )
            for r in item_rows
        ]
        return build_custom_price_book(
            code=pb.code,
            name=pb.name,
            region_code=pb.region_code,
            currency=pb.currency,
            version=pb.version,
            base_region_code=pb.base_region_code,
            material_multiplier=pb.material_multiplier,
            labor_multiplier=pb.labor_multiplier,
            overhead_pct=pb.overhead_pct,
            contingency_pct=pb.contingency_pct,
            overrides=overrides,
        )


def list_materials_catalog_dicts(
    *,
    category: str | None = None,
    trade: str | None = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    trade_enum: TradeCode | None = None
    if trade:
        try:
            trade_enum = TradeCode(trade)
        except ValueError as exc:
            raise BadRequestError(f"Unknown trade code: {trade!r}", code="INVALID_TRADE") from exc
    return [
        m.model_dump(mode="json")
        for m in list_material_catalog(category=category, trade=trade_enum, query=query)
    ]


async def list_price_books(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
) -> list[PriceBookSummaryDTO]:
    builtin = [
        PriceBookSummaryDTO(
            id=None,
            source="builtin",
            code=pb.code,
            name=pb.name,
            region_code=pb.region_code,
            base_region_code=pb.region_code,
            currency=pb.currency,
            version=pb.version,
            material_multiplier=pb.material_multiplier,
            labor_multiplier=pb.labor_multiplier,
            overhead_pct=pb.default_overhead_pct,
            contingency_pct=pb.default_contingency_pct,
            is_default=(pb.code == "US-NAT"),
            override_count=0,
            created_at=None,
        )
        for pb in BUILTIN_PRICE_BOOKS.values()
    ]

    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(PriceBookRecord)
                .where(PriceBookRecord.org_id == principal.org_id)
                .order_by(desc(PriceBookRecord.created_at))
            )
        ).all()
        counts_rows = (
            await session.execute(
                select(PriceItemRecord.price_book_id, func.count(PriceItemRecord.id))
                .where(PriceItemRecord.org_id == principal.org_id)
                .group_by(PriceItemRecord.price_book_id)
            )
        ).all()
        counts = {row[0]: int(row[1]) for row in counts_rows}

    custom = [
        PriceBookSummaryDTO(
            id=r.id,
            source="organization",
            code=r.code,
            name=r.name,
            region_code=r.region_code,
            base_region_code=r.base_region_code,
            currency=r.currency,
            version=r.version,
            material_multiplier=r.material_multiplier,
            labor_multiplier=r.labor_multiplier,
            overhead_pct=r.overhead_pct,
            contingency_pct=r.contingency_pct,
            is_default=r.is_default,
            override_count=counts.get(r.id, 0),
            created_at=r.created_at,
        )
        for r in rows
    ]
    return [*custom, *builtin]


async def create_price_book(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    payload: CreatePriceBookRequest,
) -> PriceBookSummaryDTO:
    try:
        get_builtin_price_book(payload.base_region_code)
    except KeyError as exc:
        raise BadRequestError(str(exc), code="INVALID_BASE_REGION") from exc

    for ov in payload.overrides:
        try:
            TradeCode(ov.trade)
        except ValueError as exc:
            raise BadRequestError(f"Unknown trade: {ov.trade!r}", code="INVALID_TRADE") from exc

    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    try:
        async with tenant_transaction(factory, ctx) as session:
            pb_id = new_uuid7()
            pb = PriceBookRecord(
                id=pb_id,
                org_id=principal.org_id,
                code=payload.code.upper(),
                name=payload.name.strip(),
                region_code=payload.region_code.upper(),
                base_region_code=payload.base_region_code.upper(),
                currency=payload.currency.upper(),
                version=payload.version.strip(),
                material_multiplier=payload.material_multiplier,
                labor_multiplier=payload.labor_multiplier,
                overhead_pct=payload.overhead_pct,
                contingency_pct=payload.contingency_pct,
                is_default=payload.is_default,
                created_by_user_id=principal.user.user_id,
            )
            session.add(pb)
            await session.flush()

            for ov in payload.overrides:
                session.add(
                    PriceItemRecord(
                        id=new_uuid7(),
                        org_id=principal.org_id,
                        price_book_id=pb_id,
                        item_code=ov.item_code,
                        trade=ov.trade,
                        description=ov.description,
                        unit=ov.unit,
                        material_rate=Decimal(f"{ov.material_rate:.4f}"),
                        labor_rate=Decimal(f"{ov.labor_rate:.4f}"),
                        waste_factor_pct=ov.waste_factor_pct,
                        embodied_carbon_kg_per_unit=ov.embodied_carbon_kg_per_unit,
                    )
                )

            await record_audit_event(
                session,
                org_id=principal.org_id,
                actor_user_id=principal.user.user_id,
                actor_kind="user",
                action="construction.price_book.created",
                resource_type="price_book",
                resource_id=str(pb_id),
                details={"code": pb.code, "version": pb.version, "overrides": len(payload.overrides)},
            )
            await session.flush()
            return PriceBookSummaryDTO(
                id=pb.id,
                source="organization",
                code=pb.code,
                name=pb.name,
                region_code=pb.region_code,
                base_region_code=pb.base_region_code,
                currency=pb.currency,
                version=pb.version,
                material_multiplier=pb.material_multiplier,
                labor_multiplier=pb.labor_multiplier,
                overhead_pct=pb.overhead_pct,
                contingency_pct=pb.contingency_pct,
                is_default=pb.is_default,
                override_count=len(payload.overrides),
                created_at=pb.created_at,
            )
    except IntegrityError as exc:
        raise ConflictError(
            f"Price book {payload.code.upper()} v{payload.version} already exists.",
            code="PRICE_BOOK_EXISTS",
        ) from exc


async def delete_price_book(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    price_book_id: uuid.UUID,
) -> None:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        res = await session.execute(
            delete(PriceBookRecord).where(
                PriceBookRecord.id == price_book_id,
                PriceBookRecord.org_id == principal.org_id,
            )
        )
        if getattr(res, "rowcount", 0) == 0:
            raise NotFoundError("Price book not found.", code="PRICE_BOOK_NOT_FOUND")
        await record_audit_event(
            session,
            org_id=principal.org_id,
            actor_user_id=principal.user.user_id,
            actor_kind="user",
            action="construction.price_book.deleted",
            resource_type="price_book",
            resource_id=str(price_book_id),
            details={},
        )


def _to_estimate_dto(rec: EstimateRecord) -> EstimateRecordResponse:
    return EstimateRecordResponse(
        id=rec.id,
        model_id=rec.model_id,
        model_revision=rec.model_revision,
        content_hash=rec.content_hash,
        price_book_code=rec.price_book_code,
        region_code=rec.region_code,
        currency=rec.currency,
        net_area_m2=rec.net_area_m2,
        direct_subtotal=float(rec.direct_subtotal),
        estimated_low=float(rec.estimated_low),
        estimated_mid=float(rec.estimated_mid),
        estimated_high=float(rec.estimated_high),
        cost_per_m2=float(rec.cost_per_m2),
        report=rec.report,
        created_at=rec.created_at,
    )


async def run_and_store_estimate(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    payload: CreateEstimateRequest,
) -> EstimateRecordResponse:
    cbm, rev, ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    pb = await _resolve_price_book(
        factory,
        org_id=org_id,
        user_id=user_id,
        region_code=payload.region_code,
        price_book_id=payload.price_book_id,
    )
    report = estimate_construction_cost(
        cbm,
        price_book=pb,
        overhead_pct=payload.overhead_pct,
        contingency_pct=payload.contingency_pct,
        tax_pct=payload.tax_pct,
    )

    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = EstimateRecord(
            id=new_uuid7(),
            org_id=org_id,
            model_id=model_id,
            model_revision=rev,
            content_hash=ch,
            price_book_code=report.price_book_code,
            region_code=report.region_code,
            currency=report.currency,
            net_area_m2=report.qto.net_room_area_m2,
            direct_subtotal=Decimal(f"{report.direct_subtotal:.4f}"),
            estimated_low=Decimal(f"{report.estimated_low:.4f}"),
            estimated_mid=Decimal(f"{report.estimated_mid:.4f}"),
            estimated_high=Decimal(f"{report.estimated_high:.4f}"),
            cost_per_m2=Decimal(f"{report.cost_per_m2:.4f}"),
            report=report.model_dump(mode="json"),
            created_by_user_id=user_id,
        )
        session.add(rec)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="construction.estimate.generated",
            resource_type="construction_estimate",
            resource_id=str(rec.id),
            details={
                "model_id": str(model_id),
                "price_book_code": report.price_book_code,
                "estimated_mid": report.estimated_mid,
                "currency": report.currency,
            },
        )
        await session.flush()
        return _to_estimate_dto(rec)


async def list_estimates(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> list[EstimateRecordResponse]:
    await _load_model_doc(factory, principal=principal, model_id=model_id)
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(EstimateRecord)
                .where(EstimateRecord.model_id == model_id, EstimateRecord.org_id == org_id)
                .order_by(desc(EstimateRecord.created_at))
                .limit(25)
            )
        ).all()
        return [_to_estimate_dto(r) for r in rows]


async def export_estimate_csv(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    estimate_id: uuid.UUID,
) -> tuple[str, str]:
    await _load_model_doc(factory, principal=principal, model_id=model_id)
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(EstimateRecord).where(
                EstimateRecord.id == estimate_id,
                EstimateRecord.model_id == model_id,
                EstimateRecord.org_id == org_id,
            )
        )
        if rec is None:
            raise NotFoundError("Estimate not found.", code="ESTIMATE_NOT_FOUND")
        report = CostEstimateReport.model_validate(rec.report)
        csv_text = export_boq_csv(report)
        filename = f"archon-boq-rev{rec.model_revision}-{rec.price_book_code}.csv"
        return filename, csv_text


async def run_budget_optimization(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    target_budget: float,
    region_code: str,
    price_book_id: uuid.UUID | None,
) -> dict[str, Any]:
    cbm, _rev, _ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    pb = await _resolve_price_book(
        factory,
        org_id=principal.org_principal.org_id,
        user_id=principal.org_principal.user.user_id,
        region_code=region_code,
        price_book_id=price_book_id,
    )
    result = optimize_budget(cbm, target_budget=target_budget, price_book=pb)
    return result.model_dump(mode="json")


async def run_and_store_schedule(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    start_date: date | None,
    region_code: str,
) -> ScheduleRecordResponse:
    cbm, rev, _ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    pb = await _resolve_price_book(
        factory,
        org_id=principal.org_principal.org_id,
        user_id=principal.org_principal.user.user_id,
        region_code=region_code,
        price_book_id=None,
    )
    qto, lines = compute_qto_and_boq(cbm, pb)
    sched = generate_construction_schedule(cbm, qto=qto, lines=lines, start_date=start_date)

    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = ScheduleRecord(
            id=new_uuid7(),
            org_id=org_id,
            model_id=model_id,
            model_revision=rev,
            start_date=sched.start_date,
            projected_end_date=sched.projected_end_date,
            total_working_days=sched.total_working_days,
            total_calendar_days=sched.total_calendar_days,
            schedule_payload=sched.model_dump(mode="json"),
            created_by_user_id=user_id,
        )
        session.add(rec)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="construction.schedule.generated",
            resource_type="construction_schedule",
            resource_id=str(rec.id),
            details={"model_id": str(model_id), "total_working_days": sched.total_working_days},
        )
        await session.flush()
        return ScheduleRecordResponse(
            id=rec.id,
            model_id=rec.model_id,
            model_revision=rec.model_revision,
            start_date=rec.start_date,
            projected_end_date=rec.projected_end_date,
            total_working_days=rec.total_working_days,
            total_calendar_days=rec.total_calendar_days,
            schedule=rec.schedule_payload,
            created_at=rec.created_at,
        )


async def list_schedules(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> list[ScheduleRecordResponse]:
    await _load_model_doc(factory, principal=principal, model_id=model_id)
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(ScheduleRecord)
                .where(ScheduleRecord.model_id == model_id, ScheduleRecord.org_id == org_id)
                .order_by(desc(ScheduleRecord.created_at))
                .limit(20)
            )
        ).all()
        return [
            ScheduleRecordResponse(
                id=r.id,
                model_id=r.model_id,
                model_revision=r.model_revision,
                start_date=r.start_date,
                projected_end_date=r.projected_end_date,
                total_working_days=r.total_working_days,
                total_calendar_days=r.total_calendar_days,
                schedule=r.schedule_payload,
                created_at=r.created_at,
            )
            for r in rows
        ]
