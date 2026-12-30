import asyncio
import pytest
import dc_lang as dc

SOURCE = 'message Hi(name: String, show: Bool = true) { text("💎 $name") }'


def test_inputs():
    p = dc.compile(SOURCE)
    assert p is dc.compile(SOURCE)
    a = p.render("Hi", name="李")
    assert a == p.render("Hi", {"name": "李"}) == p.render("Hi", ["李"]) == p.render("Hi", "李", False)
    assert a["components"][0]["content"] == "💎 李"
    assert asyncio.run(dc.render_async(SOURCE, "Hi", "李")) == a
    assert asyncio.run(p.render_async("Hi", "李")) == a
    dc.clear_cache()
    assert p is not dc.compile(SOURCE)


def test_errors():
    with pytest.raises(dc.CompileError) as err:
        dc.compile('message Hi() { text("💎") @ }')
    d = err.value.diagnostic
    assert d["code"].startswith("DC") and d["start"]["byte"] > d["start"]["column"]
    for args in [(), (5,), ("a", True, False)]:
        with pytest.raises(dc.RenderError):
            dc.render(SOURCE, "Hi", *args)
    with pytest.raises(TypeError):
        dc.render(SOURCE, "Hi", "Ada", show=True)


def test_reload(tmp_path):
    path = tmp_path / "test.dc"
    f = dc.TemplateFile(path)
    path.write_text(SOURCE, encoding="utf-8")
    first = f.reload()
    path.write_text("message {", encoding="utf-8")
    with pytest.raises(dc.CompileError):
        f.reload()
    assert first is f.last_good
    path.write_text(SOURCE.replace("💎", "🧡"), encoding="utf-8")
    assert asyncio.run(f.render_async("Hi", "Ия"))["components"][0]["content"] == "🧡 Ия"


def test_import_payload(tmp_path):
    import dc_lang
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "dc-lang-rust/tests"
    for name in ("Feedback", "Welcome", "Rewards"):
        # Standalone SDK jobs only check out the Python repository.
        path = root / "shared/expected" / (name + ".json")
        if not path.exists():
            continue
        source = dc_lang.import_file(path)
        assert source == dc_lang.import_json(path.read_text(encoding="utf-8"))
        assert source == (root / "import" / (name + ".dc")).read_text(encoding="utf-8")
        assert dc_lang.import_json(json.dumps(dc_lang.compile(source).render("Imported"))) == source
    bad = tmp_path / "bad.json"
    bad.write_text('{"components":[{"type":99}]}')
    with pytest.raises(ValueError, match=r"components\[0\].type"):
        dc_lang.import_file(bad)
