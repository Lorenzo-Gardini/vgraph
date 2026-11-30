"""YAML graph file model: parsing, canonical dump and JSON Schema."""

from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, field_validator
from yaml.constructor import ConstructorError


class StrictLoader(yaml.BaseLoader):
    """BaseLoader (every scalar stays a string) that refuses duplicate mapping keys.

    Plain YAML keeps the last duplicate, which would silently drop a node or an input.
    """

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[str] = set()
        for key, _ in node.value:
            if isinstance(key, yaml.ScalarNode):
                if key.value in seen:
                    raise ConstructorError(
                        "while constructing a mapping",
                        node.start_mark,
                        f"found duplicate key {key.value!r}",
                        key.start_mark,
                    )
                seen.add(key.value)
        return super().construct_mapping(node, deep)


class NodeSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fn: str
    next: list[str] | dict[str, str] = []


class GraphFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vgraph: int
    nodes: dict[str, NodeSpec]

    @field_validator("vgraph")
    @classmethod
    def _check_version(cls, v: int) -> int:
        if v != 1:
            raise ValueError(f"unsupported format version: {v}")
        return v


def parse_graph_yaml(text: str) -> GraphFile:
    # Strings only, so keys like YES/NO/ON are not turned into bools.
    return GraphFile.model_validate(yaml.load(text, Loader=StrictLoader))  # noqa: S506


def dump_graph_yaml(graph: GraphFile) -> str:
    data = graph.model_dump(exclude_defaults=True)
    return yaml.safe_dump(data, sort_keys=False, default_flow_style=None)


def graph_json_schema() -> dict[str, Any]:
    return GraphFile.model_json_schema()
