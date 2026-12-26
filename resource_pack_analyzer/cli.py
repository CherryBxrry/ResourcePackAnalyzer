import argparse
from collections import Counter
from pathlib import Path

from .indexer import build_index
from .models import ResourcePackIndex


def print_inspection(index: ResourcePackIndex) -> None:
    """Print a summary of the indexed resource pack."""

    print("=" * 65)
    print("RESOURCE PACK INSPECTION")
    print("=" * 65)

    print(f"\nProject: {index.root}")

    print("\nDOCUMENTS")
    print("-" * 65)

    print(f"JSON files discovered: {index.discovered_files}")
    print(f"Successfully parsed:  {len(index.documents)}")
    print(f"Failed to parse:      {index.parse_failures}")
    print(f"Indexing issues:       {len(index.issues)}")

    print("\nRESOURCE DEFINITIONS")
    print("-" * 65)

    for kind in sorted(index.definitions):
        count = index.count(kind)
        duplicates = index.duplicate_identifiers(kind)

        print(
            f"{kind:25} {count:7} "
            f"({len(duplicates)} duplicate identifiers)",
        )

    print("\nSUBPACKS")
    print("-" * 65)

    subpacks = sorted(
        {
            document.subpack
            for document in index.documents
            if document.subpack is not None
        },
    )

    if subpacks:
        for subpack in subpacks:
            print(f"- {subpack}")
    else:
        print("No subpacks found.")

    print("\nREFERENCES")
    print("-" * 65)

    reference_statuses = Counter(
        reference.status
            for reference in index.references
    )

    print(f"Total references: {len(index.references)}")

    for status, count in sorted(reference_statuses.items()):
        print(f"{status:25} {count:7}")

    print("\nANIMATION CONTROLLERS")
    print("-" * 65)

    print(
        f"Controller definitions: "
        f"{index.count('animation_controller')}",
    )

    print(
        f"State transitions:      "
        f"{len(index.transitions)}",
    )

    print(
        f"Molang expressions:     "
        f"{len(index.molang_uses)}",
    )

    print("\nANIMATION ALIAS RESOLUTION")
    print("-" * 65)

    alias_statuses = Counter(
        resolution.status
            for resolution in index.animation_alias_resolutions
    )

    print(
        f"Entity-specific resolutions: "
        f"{len(index.animation_alias_resolutions)}",
    )

    for status, count in sorted(alias_statuses.items()):
        print(f"{status:25} {count:7}")

    print("\nDUPLICATE IDENTIFIERS")
    print("-" * 65)

    found_duplicates = False

    for kind in sorted(index.definitions):
        duplicates = index.duplicate_identifiers(kind)

        for identifier, count in sorted(duplicates.items()):
            found_duplicates = True

            print(
                f"{kind}: {identifier} "
                f"({count} definitions)",
            )

    if not found_duplicates:
        print("No duplicate identifiers found.")

    print("\nISSUES")
    print("-" * 65)

    if not index.issues:
        print("No issues found.")

    else:
        for issue in index.issues[:20]:
            print(f"[{issue.severity.upper()}] {issue.path}")
            print(f"    {issue.message}")

        remaining = len(index.issues) - 20

        if remaining > 0:
            print(f"... and {remaining} additional issues.")

    print("\n" + "=" * 65)
    print("INSPECTION COMPLETE")
    print("=" * 65)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="resource_pack_analyzer",
        description="Minecraft Bedrock resource-pack analysis engine.",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect and index a resource pack.",
    )

    inspect_parser.add_argument(
        "directory",
        type=Path,
        help="Path to the extracted resource pack.",
    )

    args = parser.parse_args()

    if args.command == "inspect":
        try:
            index = build_index(args.directory)

        except (OSError, ValueError) as exc:
            parser.error(str(exc))

        print_inspection(index)


if __name__ == "__main__":
    main()
