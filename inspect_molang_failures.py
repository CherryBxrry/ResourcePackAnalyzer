
import argparse

from pathlib import Path
from pprint import pprint

from resource_pack_analyzer.indexer import build_index


EXPRESSIONS = {
    "(v.melee_spear_equipped) ? {",
    "};",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Locate rejected Molang expressions in a resource pack.",
    )

    parser.add_argument(
        "directory",
        type=Path,
        help="Path to the extracted resource pack.",
    )

    args = parser.parse_args()

    print("Building resource-pack index...")

    index = build_index(args.directory)

    print()
    print(f"Indexed documents: {len(index.documents)}")
    print(f"Molang occurrences: {len(index.molang_uses)}")

    # ---------------------------------------------------------
    # Find rejected expressions
    # ---------------------------------------------------------

    for expression in sorted(EXPRESSIONS):
        print()
        print("=" * 80)
        print(f"EXPRESSION: {expression}")
        print("=" * 80)

        matches = [
            use
            for use in index.molang_uses
            if use.expression == expression
        ]

        print(f"Occurrences found: {len(matches)}")

        if not matches:
            print("No matching occurrences.")
            continue

        # -----------------------------------------------------
        # Display each source occurrence
        # -----------------------------------------------------

        for position, use in enumerate(matches, start=1):
            source = use.source

            print()
            print(f"Occurrence [{position}]")
            print("-" * 80)

            print(f"Resource kind:  {source.kind}")
            print(f"Identifier:     {source.identifier}")
            print(f"Source file:    {source.document.relative_path}")
            print(f"Subpack:        {source.document.subpack}")
            print(f"JSON path:      {source.json_path}")
            print(f"Purpose:        {use.purpose}")
            print(f"Context:        {use.context}")

            # -------------------------------------------------
            # Display the relevant source data
            # -------------------------------------------------

            if source.kind in {"entity", "attachable"}:
                print("\nEntity/attachable scripts:")
                pprint(
                    source.data.get("scripts"),
                    sort_dicts=False,
                )

            elif source.kind == "animation":
                print("\nAnimation definition:")
                pprint(
                    source.data,
                    sort_dicts=False,
                )

            elif source.kind == "animation_controller":
                print("\nAnimation controller:")
                pprint(
                    source.data,
                    sort_dicts=False,
                )

            else:
                print("\nResource definition:")
                pprint(
                    source.data,
                    sort_dicts=False,
                )


if __name__ == "__main__":
    main()
