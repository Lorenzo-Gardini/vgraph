"""Example functions for graphs/ingest.yaml: read a CSV or JSON file and merge it into a report."""

import asyncio
import csv
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from vgraph import branch, node

DELAY = 0.5  # seconds each node sleeps, so the UI shows the blue "running" state

Table = list[dict[str, str]]


class CsvError(Exception):
    pass


class Fmt(Enum):
    CSV = "csv"
    JSON = "json"


@dataclass
class Parsed:
    table: Table
    n_rows: int


class Report:  # not a dataclass: merge has a single output, "merge"
    def __init__(self, n_rows: int, summary: str):
        self.n_rows = n_rows
        self.summary = summary


@node
async def read_input(path: Path) -> Path:
    await asyncio.sleep(DELAY)
    if not path.exists():
        raise FileNotFoundError(path)
    return path


@branch
async def by_format(path: Path) -> Fmt:
    await asyncio.sleep(DELAY)
    return Fmt(path.suffix[1:])  # unknown suffix -> ValueError -> red node


@node
async def parse_csv(path: Path) -> Parsed:
    await asyncio.sleep(DELAY)
    lines = path.read_text().splitlines()
    if lines[0] != "region,product,units":
        raise CsvError(f"unexpected header: {lines[0]!r}")
    table = list(csv.DictReader(lines))
    if any(None in row.values() for row in table):
        raise CsvError("row with missing fields")
    return Parsed(table, len(table))


@node(out="table")
async def parse_json(path: Path) -> Table:
    await asyncio.sleep(DELAY)
    return json.loads(path.read_text())


@node
async def merge(table: Table | CsvError) -> Report:
    await asyncio.sleep(DELAY)
    if isinstance(table, CsvError):
        return Report(0, f"skipped: {table}")
    return Report(len(table), f"{len(table)} rows")
