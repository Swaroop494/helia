from helia.controller import identity


def test_implementation_hash_without_source_checkout(monkeypatch, tmp_path):
    from_checkout = identity.implementation_hash()
    assert identity.source_checkout() is not None

    monkeypatch.setattr(identity, "TOOL_ROOT", tmp_path)
    assert identity.source_checkout() is None
    installed = identity.implementation_hash()
    assert installed == identity.implementation_hash()
    assert installed != from_checkout
    assert "pydantic==" in identity._dependencies()
