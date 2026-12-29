import json
from collections import Counter
from pathlib import Path

import ijson

REPORT_PATH = Path(
    r"reports\resource_pack_analysis.json",
)

OUTPUT_PATH = Path(
    r"reports\geometry_review.json",
)


def read_summary(path: Path) -> dict:
    """Read the small summary section without loading the full report."""

    with path.open("rb") as file:
        return next(ijson.items(file, "summary"))


def compact_resolution(item: dict) -> dict:
    """Keep the fields needed to investigate a geometry selection."""

    return {
        "owner": item.get("owner"),
        "controller": item.get("controller"),
        "geometry_alias": item.get("geometry_alias"),
        "target_identifier": item.get("target_identifier"),
        "target_definition": item.get("target_definition"),
        "status": item.get("status"),
        "activation_condition": item.get("activation_condition"),
        "branch_conditions": item.get("branch_conditions"),
        "array_selections": item.get("array_selections"),
    }


def main() -> None:
    if not REPORT_PATH.is_file():
        raise FileNotFoundError(REPORT_PATH)

    summary = read_summary(REPORT_PATH)

    status_counts = Counter()
    unresolved = []
    resolved_examples = []

    with REPORT_PATH.open("rb") as file:
        resolutions = ijson.items(
            file,
            "analyses.render_controller_geometry.resolutions.item",
        )

        for item in resolutions:
            status = item.get("status", "unknown")
            status_counts[status] += 1

            if status != "resolved":
                unresolved.append(compact_resolution(item))

            elif len(resolved_examples) < 5:
                resolved_examples.append(compact_resolution(item))

    result = {
        "source_report": str(REPORT_PATH),
        "summary": summary,
        "geometry_status_counts": dict(status_counts),
        "unresolved_selections": unresolved,
        "resolved_examples": resolved_examples,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"Original report: {REPORT_PATH}")
    print(f"Compact report:  {OUTPUT_PATH}")
    print(f"Geometry statuses: {dict(status_counts)}")
    print(f"Unresolved selections: {len(unresolved)}")


if __name__ == "__main__":
    main()
