"""Validated public objects for study ingestion and round execution."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, str_strip_whitespace=True)


class KnownValue(StrictModel):
    status: Literal['unknown', 'known'] = 'unknown'
    value: str | None = None

    @model_validator(mode='after')
    def known_requires_value(self):
        if self.status == 'known' and not (self.value or '').strip():
            raise ValueError('已知信息需要填写依据或数值')
        if self.status == 'unknown' and self.value is not None:
            raise ValueError('未知信息的value应为null')
        return self


class Sample(StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    composition: str = Field(min_length=1)
    role: Literal['control', 'target', 'reference'] = 'control'
    treatment: KnownValue = Field(default_factory=KnownValue)
    energy_reference: KnownValue = Field(default_factory=KnownValue)


class Relationship(StrictModel):
    control_id: str
    target_id: str
    treatment_difference: str = Field(min_length=1)


class Evidence(StrictModel):
    id: str
    kind: Literal['reference', 'assignment', 'experimental', 'note']
    source: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    applicability: str = Field(min_length=1)
    region: str | None = None
    sample_id: str | None = None
    group_index: int | None = Field(default=None, ge=0)
    confirmed: bool = False
    candidate_ids: list[str] = Field(default_factory=list)
    required_regions: list[str] = Field(default_factory=list)


class SpectrumInput(StrictModel):
    sample_id: str
    region: str
    content: str
    filename: str = 'spectrum.csv'
    energy_unit: Literal['eV'] = 'eV'
    intensity_unit: KnownValue = Field(default_factory=KnownValue)
    acquisition: dict[str, float | str | None] = Field(default_factory=dict)
