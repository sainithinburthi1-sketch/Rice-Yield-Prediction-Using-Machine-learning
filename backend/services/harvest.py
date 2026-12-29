"""Serve the same frozen coefficients as the browser without external providers."""

import json
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

MODELS = json.loads((Path(__file__).parents[1] / "data/harvest.json").read_text())
router = APIRouter()


class Harvest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    model: Literal["district", "30", "60", "90"]
    inputs: list[float] = Field(
        min_length=1,
        max_length=3,
        description="Last three Telangana yields from consecutive years in the same season oldest first (kg/ha), or one trial height (cm)",
    )


@router.post("/harvest", tags=["Measured yield"])
def harvest(request: Harvest):
    m = MODELS[request.model]
    if len(request.inputs) != len(m["weights"]) or any(
        not lo <= x <= hi for x, lo, hi in zip(request.inputs, m["low"], m["high"])
    ):
        raise HTTPException(422, "Wrong number of inputs or outside training range")
    effects = [
        (x - mu) * w for x, mu, w in zip(request.inputs, m["means"], m["weights"])
    ]
    estimate = m["base"] + sum(effects)
    return dict(
        model=request.model,
        region=m.get("state","Indian rice trials"),
        training_source="reported_district"
        if request.model == "district"
        else "experimental_grain_yield",
        yield_kg_ha=estimate,
        base=m["base"],
        shap_kg_ha=effects,
        residual_range=[max(0, estimate - m["radius"]), estimate + m["radius"]],
        validation=m["metrics"],
        research_only=True,
    )
