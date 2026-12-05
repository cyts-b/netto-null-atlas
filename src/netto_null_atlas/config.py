"""Geological definitions of the storage-barrier complexes, read from TOML."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

DEFAULT_CONFIG = files("netto_null_atlas") / "sbk.toml"


@dataclass(frozen=True)
class ColourClass:
    """A map colour class of the Speicher-Kataster (thickness and depth class)."""

    colour: str
    file_code: str
    description: str = ""


@dataclass(frozen=True)
class StorageType:
    """A pairing of barrier and storage colour classes (e.g. permanent: green ∩ kaki)."""

    name: str
    barrier_colour: str
    storage_colour: str
    description: str = ""


@dataclass(frozen=True)
class Complex:
    """A storage-barrier complex: union of storage units intersected with one barrier unit."""

    id: str
    storage: tuple[str, ...]
    barrier: str

    @property
    def storage_label(self) -> str:
        return "/".join(self.storage)


@dataclass(frozen=True)
class Config:
    analysis_crs: str
    area_crs: str
    storage_units: tuple[str, ...]
    barrier_units: tuple[str, ...]
    storage_classes: tuple[ColourClass, ...]
    barrier_classes: tuple[ColourClass, ...]
    storage_types: tuple[StorageType, ...]
    complexes: tuple[Complex, ...]

    def storage_type(self, name: str) -> StorageType:
        for st in self.storage_types:
            if st.name == name:
                return st
        raise KeyError(f"unknown storage type {name!r}")


def load_config(path: Path | None = None) -> Config:
    """Load and validate a configuration file; defaults to the bundled definitions."""
    text = Path(path).read_text("utf-8") if path else DEFAULT_CONFIG.read_text("utf-8")
    raw = tomllib.loads(text)
    cfg = Config(
        analysis_crs=raw["crs"]["analysis"],
        area_crs=raw["crs"]["area_reporting"],
        storage_units=tuple(raw["units"]["storage"]),
        barrier_units=tuple(raw["units"]["barrier"]),
        storage_classes=tuple(ColourClass(**c) for c in raw["classes"]["storage"]),
        barrier_classes=tuple(ColourClass(**c) for c in raw["classes"]["barrier"]),
        storage_types=tuple(StorageType(**s) for s in raw["storage_types"]),
        complexes=tuple(
            Complex(id=c["id"], storage=tuple(c["storage"]), barrier=c["barrier"])
            for c in raw["complexes"]
        ),
    )
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    ids = [c.id for c in cfg.complexes]
    if len(set(ids)) != len(ids):
        raise ValueError("complex identifiers must be unique")
    for c in cfg.complexes:
        if not c.storage:
            raise ValueError(f"{c.id}: at least one storage unit is required")
        unknown = [u for u in c.storage if u not in cfg.storage_units]
        if unknown:
            raise ValueError(f"{c.id}: unknown storage units {unknown}")
        if c.barrier not in cfg.barrier_units:
            raise ValueError(f"{c.id}: unknown barrier unit {c.barrier!r}")
    storage_colours = {k.colour for k in cfg.storage_classes}
    barrier_colours = {k.colour for k in cfg.barrier_classes}
    for st in cfg.storage_types:
        if st.storage_colour not in storage_colours or st.barrier_colour not in barrier_colours:
            raise ValueError(f"storage type {st.name}: unknown colour class")
