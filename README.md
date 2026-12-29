# ResourcePackAnalyzer

A Python application for analysing Minecraft Bedrock resource packs.

ResourcePackAnalyzer indexes resource definitions, extracts resource
relationships, analyses Molang expressions and resolves render-controller
geometry selections.

The application is read-only: it does not modify the resource packs
being inspected.

## Features

- Recursive JSON and JSONC discovery.
- Modern and legacy geometry indexing.
- Entity and attachable indexing.
- Animation and animation-controller indexing.
- Render-controller reference extraction.
- Subpack-aware resource resolution.
- Vanilla resource-pack fallback.
- Molang expression extraction and validation.
- Reconstruction of multi-entry entity scripts.
- Molang source-location tracking.
- Render-controller geometry analysis.
- Dynamic geometry-array analysis.
- JSON analysis reports.
- Diagnostic logging.

## Requirements

- Python 3.10 or newer.

There are no third-party runtime dependencies.

## Installation

Clone the repository:

```powershell
git clone https://github.com/CherryBxrry/ResourcePackAnalyzer.git
cd ResourcePackAnalyzer
```

Create a virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.venv\Scripts\Activate.ps1
```

Install the application:

```powershell
python -m pip install -e .
```

## Usage

Inspect a resource pack:

```powershell
python -m resource_pack_analyzer inspect "PATH_TO_RESOURCE_PACK" `
    --vanilla-directory "PATH_TO_VANILLA_RESOURCE_PACK"
```

Show individual geometry selections:

```powershell
python -m resource_pack_analyzer inspect "PATH_TO_RESOURCE_PACK" `
    --vanilla-directory "PATH_TO_VANILLA_RESOURCE_PACK" `
    --geometry-details
```

Choose a report destination:

```powershell
python -m resource_pack_analyzer inspect "PATH_TO_RESOURCE_PACK" `
    --vanilla-directory "PATH_TO_VANILLA_RESOURCE_PACK" `
    --report-file "reports/analysis.json"
```

## Reports

The JSON report contains:

- Resource-pack metadata.
- Parsed document information.
- Resource definitions.
- Resource references and their resolution statuses.
- Animation-controller transitions.
- Animation-alias resolutions.
- Molang expressions and source locations.
- Molang validation results.
- Geometry selections and their source locations.
- Duplicate resource identifiers.
- Parsing and indexing issues.

The report schema version is stored in `schema_version`.

## Development

Run the test suite:

```powershell
python -m unittest discover -s tests -v
```

Run Ruff:

```powershell
ruff check .
ruff format --check .
```

## Architecture

The application is divided into distinct layers:

- `parsers`: JSONC and Molang parsing.
- `indexing`: resource definition, relationship and Molang extraction.
- `resolution`: subpack-aware and vanilla-fallback reference resolution.
- `analysis`: Molang and geometry analysis.
- `reporting`: JSON serialization.
- `inspection`: complete inspection orchestration.
- `cli`: command-line interface and terminal output.

The target and vanilla resource packs are indexed independently.
Vanilla resources are used as a fallback during resolution and are not
inserted into the target index.