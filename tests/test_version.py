import vgraph


def test_version_matches_metadata():
    from importlib.metadata import version

    assert vgraph.__version__ == version("vgraph")


def test_public_api_exports():
    assert {"Execution", "Param"} <= set(vgraph.__all__)
    assert all(hasattr(vgraph, name) for name in vgraph.__all__)
