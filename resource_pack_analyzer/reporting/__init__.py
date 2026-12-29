"""Public reporting interfaces."""

from .json_report import (
    inspection_to_dict,
    write_json_report,
)

__all__ = [
    "inspection_to_dict",
    "write_json_report",
]
