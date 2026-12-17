from __future__ import annotations

from . import DATASET_VERSION
from .district_data import DISTRICT_ASSUMPTIONS, DISTRICT_CENTER


def get_district() -> dict:
    return {
        "name": "Central Chicago illustrative district",
        "center": dict(DISTRICT_CENTER),
        "source": "Prepared illustrative geography; not verified municipal data",
        "assumptions": DISTRICT_ASSUMPTIONS,
        "datasetVersion": DATASET_VERSION,
    }
