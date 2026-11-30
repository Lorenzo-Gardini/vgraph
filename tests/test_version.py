import vgraph


def test_version_matches_metadata():
    from importlib.metadata import version

    assert vgraph.__version__ == version("vgraph")
