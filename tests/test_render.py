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
