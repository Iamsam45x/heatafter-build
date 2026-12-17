from __future__ import annotations

from . import DATASET_VERSION
from .district_data import DISTRICT_ASSUMPTIONS, DISTRICT_CENTER


def get_district() -> dict:
    return {
        "name": "Central Hyderabad modeled district",
        "center": dict(DISTRICT_CENTER),
        "source": "Hyderabad city-center reference; illustrative district extent, not an official boundary",
        "assumptions": DISTRICT_ASSUMPTIONS,
        "datasetVersion": DATASET_VERSION,
    }
