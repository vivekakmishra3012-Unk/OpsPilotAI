"""Pydantic v2 schemas for equipment registry and sensor channel thresholds."""

import re
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EquipmentStatus = Literal["healthy", "attention", "critical", "maintenance", "archived"]

_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")
_SENSOR_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,99}$")


class SensorCreateRequest(BaseModel):
    sensor_key: str = Field(min_length=2, max_length=100)
    display_name: str = Field(min_length=2, max_length=150)
    unit: str = Field(min_length=1, max_length=32)
    warning_min: float | None = None
    warning_max: float | None = None
    critical_min: float | None = None
    critical_max: float | None = None

    @field_validator("sensor_key")
    @classmethod
    def validate_sensor_key(cls, v: str) -> str:
        cleaned = v.strip().lower().replace(" ", "_").replace("-", "_")
        if not _SENSOR_KEY_RE.match(cleaned):
            raise ValueError(
                "sensor_key must start with a letter and contain only lowercase letters, "
                "digits, and underscores."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_threshold_bounds(self) -> "SensorCreateRequest":
        if (
            self.warning_min is not None
            and self.warning_max is not None
            and self.warning_min >= self.warning_max
        ):
            raise ValueError("warning_min must be strictly less than warning_max.")
        if (
            self.critical_min is not None
            and self.critical_max is not None
            and self.critical_min >= self.critical_max
        ):
            raise ValueError("critical_min must be strictly less than critical_max.")
        if (
            self.warning_max is not None
            and self.critical_max is not None
            and self.critical_max < self.warning_max
        ):
            raise ValueError("critical_max must be greater than or equal to warning_max.")
        if (
            self.warning_min is not None
            and self.critical_min is not None
            and self.critical_min > self.warning_min
        ):
            raise ValueError("critical_min must be less than or equal to warning_min.")
        return self


class SensorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    equipment_id: uuid.UUID
    sensor_key: str
    display_name: str
    unit: str
    warning_min: float | None
    warning_max: float | None
    critical_min: float | None
    critical_max: float | None
    created_at: datetime


class EquipmentCreateRequest(BaseModel):
    equipment_code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    manufacturer: str | None = Field(default=None, max_length=150)
    model: str | None = Field(default=None, max_length=150)
    serial_number: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=200)
    installation_date: date | None = None
    status: Literal["healthy", "attention", "critical", "maintenance"] = "healthy"
    operating_parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("equipment_code")
    @classmethod
    def validate_code(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not _CODE_RE.match(cleaned):
            raise ValueError(
                "equipment_code may only contain alphanumeric characters, dashes, and underscores."
            )
        return cleaned

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str) -> str:
        return v.strip().lower()


class EquipmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    manufacturer: str | None = Field(default=None, max_length=150)
    model: str | None = Field(default=None, max_length=150)
    serial_number: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=200)
    installation_date: date | None = None
    status: EquipmentStatus | None = None
    operating_parameters: dict[str, Any] | None = None

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        return v.strip().lower() if v is not None else None


class EquipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    equipment_code: str
    name: str
    category: str
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    location: str | None
    installation_date: date | None
    status: EquipmentStatus
    operating_parameters: dict[str, Any]
    data_origin: str
    archived_at: datetime | None
    sensor_count: int = 0
    created_at: datetime
    updated_at: datetime


class EquipmentDetailResponse(EquipmentResponse):
    sensors: list[SensorResponse] = Field(default_factory=list)
    document_count: int = 0
    incident_count: int = 0
    work_order_count: int = 0


class EquipmentListResponse(BaseModel):
    items: list[EquipmentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    categories: list[str] = Field(default_factory=list)
