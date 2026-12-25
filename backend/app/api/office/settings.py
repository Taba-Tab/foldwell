"""Prices, terms, drawing rules, towns, trucks and the company itself. Only for the owner."""

from typing import Any

from fastapi import APIRouter

from app.api.deps import OwnerRead, OwnerWrite
from app.schemas.office import NewTruckIn, SettingsIn, SettingsLookIn, TownIn, TruckIn
from app.services import settings_editor as editor

router = APIRouter(prefix="/settings")


@router.get("")
def read_settings(ctx: OwnerRead) -> dict[str, Any]:
    return editor.overview(ctx)


@router.put("")
def save_settings(form: SettingsIn, ctx: OwnerWrite) -> dict[str, Any]:
    editor.save(ctx, form.values)
    return editor.overview(ctx)


@router.post("/look")
def try_settings(form: SettingsLookIn, ctx: OwnerRead) -> dict[str, Any]:
    """One event with the saved values and with these. Saves nothing."""
    return editor.example(ctx, form.values, form.example)


@router.post("/towns", status_code=201)
def add_town(form: TownIn, ctx: OwnerWrite) -> dict[str, Any]:
    editor.add_town(ctx, form.name, form.zips, form.price, form.minutes)
    return editor.overview(ctx)


@router.put("/towns/{town_id}")
def change_town(town_id: int, form: TownIn, ctx: OwnerWrite) -> dict[str, Any]:
    editor.change_town(ctx, editor.get_town(ctx, town_id), form.name, form.zips, form.price, form.minutes)
    return editor.overview(ctx)


@router.post("/trucks", status_code=201)
def add_truck(form: NewTruckIn, ctx: OwnerWrite) -> dict[str, Any]:
    editor.add_truck(ctx, form.name, form.volume, form.weight)
    return editor.overview(ctx)


@router.put("/trucks/{truck_id}")
def change_truck(truck_id: int, form: TruckIn, ctx: OwnerWrite) -> dict[str, Any]:
    editor.change_truck(ctx, editor.get_truck(ctx, truck_id), form.name, form.volume, form.weight, form.is_active)
    return editor.overview(ctx)
