import argparse
import ctypes
import json
import sys
import uuid
from pathlib import Path
from tkinter import filedialog

MANIFEST_NAME = "identifiers.json"
MANIFEST_VERSION = 1


def get_dir() -> Path | None:
    file_path = filedialog.askdirectory(
        title="Select project directory",
    )

    if not file_path:
        return None

    return Path(file_path).resolve()


def validate_filename(filename: str) -> None:
    """Validate a filename for compatibility with Windows."""

    if not filename or filename in {".", ".."}:
        raise ValueError(f"Invalid filename: {filename!r}")

    if Path(filename).name != filename:
        raise ValueError(f"Filename cannot contain a directory: {filename!r}")

    if any(char in filename for char in '<>:"/\\|?*'):
        raise ValueError(f"Filename contains invalid characters: {filename!r}")

    if any(ord(char) < 32 for char in filename):
        raise ValueError(f"Filename contains control characters: {filename!r}")

    if filename.endswith((" ", ".")):
        raise ValueError(f"Filename cannot end with a space or period: {filename!r}")

    reserved_names = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }

    if Path(filename).stem.upper() in reserved_names:
        raise ValueError(f"Filename is reserved by Windows: {filename!r}")


def get_identifier(data: dict) -> str | None:
    """Extract and normalise a Minecraft geometry identifier."""

    geometry = data.get("minecraft:geometry")

    if not isinstance(geometry, list) or len(geometry) != 1:
        return None

    geometry_data = geometry[0]

    if not isinstance(geometry_data, dict):
        return None

    description = geometry_data.get("description")

    if not isinstance(description, dict):
        return None

    identifier = description.get("identifier")

    if not isinstance(identifier, str):
        return None

    identifier = identifier.strip()

    if not identifier or "unused" in identifier.casefold():
        return None

    identifier = (
        identifier
        .removeprefix("geometry.")
        .removeprefix("oreville_ans.")
    )

    return identifier or None


def write_manifest(root: Path, manifest: dict) -> Path:
    """Write the manifest atomically."""

    manifest_path = root / MANIFEST_NAME
    temporary_path = root / f".{MANIFEST_NAME}.{uuid.uuid4().hex}.tmp"

    try:
        with open(temporary_path, "w", encoding="utf-8") as f:
            json.dump(
                manifest,
                f,
                indent=4,
                ensure_ascii=False,
            )

        temporary_path.replace(manifest_path)

    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    return manifest_path


def create_manifest(root: Path, force: bool = False) -> None:
    """Inspect JSON files and generate a rename manifest."""

    manifest_path = root / MANIFEST_NAME

    if manifest_path.exists() and not force:
        raise FileExistsError(
            f"{manifest_path} already exists. "
            "Use --force to overwrite it.",
        )

    parsing_text = f"PARSING {root}..."
    divider = "-" * (len(parsing_text) + 1)

    print(divider)
    print(parsing_text)
    print(divider)

    renames: dict[str, str] = {}
    duplicates: dict[str, str] = {}
    seen_identifiers: set[str] = set()

    skipped = 0

    for file_path in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        if not file_path.is_file() or file_path.suffix.lower() != ".json":
            continue

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

        except (OSError, json.JSONDecodeError) as exc:
            print(f"SKIPPED {file_path.name}: {exc}")
            skipped += 1
            continue

        if not isinstance(data, dict):
            skipped += 1
            continue

        identifier = get_identifier(data)

        if identifier is None:
            skipped += 1
            continue

        new_name = f"{identifier}{file_path.suffix}"

        try:
            validate_filename(new_name)

        except ValueError as exc:
            print(f"SKIPPED {file_path.name}: {exc}")
            skipped += 1
            continue

        identifier_key = identifier.casefold()

        if identifier_key in seen_identifiers:
            duplicates[file_path.name] = identifier
            continue

        renames[file_path.name] = new_name
        seen_identifiers.add(identifier_key)

        print(f"{file_path.name} -> {new_name}")

    manifest = {
        "version": MANIFEST_VERSION,
        "renames": renames,
        "duplicates": duplicates,
    }

    manifest_path = write_manifest(root, manifest)

    print()
    print("PARSING COMPLETE.")
    print(f"Renames:   {len(renames)}")
    print(f"Duplicates: {len(duplicates)}")
    print(f"Skipped:   {skipped}")
    print(f"Manifest:  {manifest_path}")


def load_manifest(root: Path) -> dict:
    """Load and validate the rename manifest."""

    manifest_path = root / MANIFEST_NAME

    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    if not isinstance(manifest, dict):
        raise ValueError("Invalid manifest format.")

    if manifest.get("version") != MANIFEST_VERSION:
        raise ValueError("Unsupported manifest version.")

    renames = manifest.get("renames")

    if not isinstance(renames, dict):
        raise ValueError("Manifest does not contain a valid rename mapping.")

    for old_name, new_name in renames.items():
        if not isinstance(old_name, str) or not isinstance(new_name, str):
            raise ValueError("Manifest contains invalid filenames.")

        validate_filename(old_name)
        validate_filename(new_name)

    return manifest


def apply_renames(root: Path, renames: dict[str, str]) -> None:
    """
    Apply a set of filename changes.

    All source files are first moved to temporary filenames.
    This allows filename swaps and other rename cycles.
    """

    pairs = [
        (old_name, new_name)
        for old_name, new_name in renames.items()
        if old_name != new_name
    ]

    if not pairs:
        print("No files need renaming.")
        return

    source_names = [old.casefold() for old, _ in pairs]
    target_names = [new.casefold() for _, new in pairs]

    if len(source_names) != len(set(source_names)):
        raise ValueError("Multiple rename entries refer to the same source filename.")

    if len(target_names) != len(set(target_names)):
        raise ValueError("Multiple files would have the same destination filename.")

    source_set = set(source_names)
    existing_names = {path.name.casefold() for path in root.iterdir()}

    # Validate all sources and destinations before changing anything.
    for old_name, new_name in pairs:
        source_path = root / old_name

        if not source_path.is_file():
            raise FileNotFoundError(f"Source file not found: {source_path}")

        if (new_name.casefold() in existing_names and new_name.casefold() not in
                source_set):
            raise FileExistsError(
                f"Destination already exists: {root / new_name}",
            )

    temporary_paths: dict[str, Path] = {}

    # Phase 1: Move all sources to unique temporary filenames.
    try:
        for old_name, _ in pairs:
            temporary_path = root / f".{uuid.uuid4().hex}.rename-tmp"

            (root / old_name).rename(temporary_path)
            temporary_paths[old_name] = temporary_path

    except Exception as exc:
        rollback_errors = []

        for old_name, temporary_path in reversed(list(temporary_paths.items())):
            try:
                if temporary_path.exists():
                    temporary_path.rename(root / old_name)
            except OSError as rollback_exc:
                rollback_errors.append(str(rollback_exc))

        if rollback_errors:
            raise RuntimeError(
                f"Staging failed: {exc}. Rollback errors: {rollback_errors}",
            ) from exc

        raise

    # Phase 2: Move the temporary files to their destination filenames.
    completed: list[tuple[str, str]] = []

    try:
        for old_name, new_name in pairs:
            temporary_paths[old_name].rename(root / new_name)
            completed.append((old_name, new_name))

    except Exception as exc:
        rollback_errors = []

        # Move completed files back to their temporary locations.
        for old_name, new_name in reversed(completed):
            try:
                (root / new_name).rename(temporary_paths[old_name])
            except OSError as rollback_exc:
                rollback_errors.append(str(rollback_exc))

        # Restore all temporary files to their original filenames.
        for old_name, temporary_path in reversed(list(temporary_paths.items())):
            try:
                if temporary_path.exists():
                    temporary_path.rename(root / old_name)
            except OSError as rollback_exc:
                rollback_errors.append(str(rollback_exc))

        if rollback_errors:
            raise RuntimeError(
                f"Renaming failed: {exc}. Rollback errors: {rollback_errors}",
            ) from exc

        raise

    print(f"Successfully renamed {len(pairs)} files.")


def rename_files(root: Path) -> None:
    """Rename files using the manifest."""

    manifest = load_manifest(root)

    renames: dict[str, str] = manifest["renames"]

    print("RENAMING FILES...")
    apply_renames(root, renames)


def revert_files(root: Path) -> None:
    """Reverse the filename changes using the manifest."""

    manifest = load_manifest(root)

    renames: dict[str, str] = manifest["renames"]

    # Reverse the original-to-new mapping.
    revert_mapping = {
        new_name: old_name
        for old_name, new_name in renames.items()
    }

    print("REVERTING FILES...")
    apply_renames(root, revert_mapping)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Identify, rename and revert Minecraft geometry files.",
    )

    parser.add_argument(
        "action",
        choices=("parse", "rename", "revert"),
        help="Operation to perform.",
    )

    parser.add_argument(
        "-d",
        "--directory",
        type=Path,
        help="Project directory. Opens a directory picker when omitted.",
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing manifest when parsing.",
    )

    args = parser.parse_args()

    root = args.directory

    if root is None:
        root = get_dir()

        if root is None:
            print("OPERATION CANCELLED.")
            return

    root = root.expanduser().resolve()

    if not root.is_dir():
        parser.error(f"Not a valid directory: {root}")

    if args.action != "parse" and args.force:
        parser.error("--force can only be used with the parse operation.")

    print(f"PROJECT DIRECTORY: {root}")
    print()

    try:
        if args.action == "parse":
            create_manifest(root, force=args.force)

        elif args.action == "rename":
            rename_files(root)

        elif args.action == "revert":
            revert_files(root)

    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    # Give the file explorer window proper resolution on Windows.
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass

    main()
