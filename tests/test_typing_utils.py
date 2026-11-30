from dataclasses import dataclass
from typing import Any

import pytest

from vgraph.typing_utils import extract_outputs, is_compatible, output_fields


@pytest.mark.parametrize(
    ("produced", "consumed", "expected"),
    [
        (int, int, True),
        (bool, int, True),
        (int, str, False),
        (list[int], list, True),
        (list[int], list[str], True),
        (Any, int, True),
        (int, Any, True),
        (int, int | None, True),
        (int | str, int, False),
    ],
)
def test_is_compatible(produced, consumed, expected):
    assert is_compatible(produced, consumed) is expected


@dataclass
class P:
    a: int
    b: str


def test_extract_outputs():
    fields = output_fields(P, "f", None)
    assert extract_outputs(P, fields, P(1, "x")) == {"a": 1, "b": "x"}
    assert extract_outputs(int, {"f": int}, 3) == {"f": 3}
