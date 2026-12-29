"""Public indexing interfaces."""

from .definitions import (
    add_definition,
    index_document,
)
from .references import (
    build_references,
    extract_controller_references,
    extract_entity_references,
)
from .molang import (
    build_molang_index,
    extract_animation_molang,
    extract_controller_molang,
    extract_entity_molang,
)

__all__ = [
    "add_definition",
    "build_molang_index",
    "build_references",
    "extract_animation_molang",
    "extract_controller_molang",
    "extract_controller_references",
    "extract_entity_molang",
    "extract_entity_references",
    "index_document",
]
