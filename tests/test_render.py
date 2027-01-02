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


def test_editor_button():
    import json
    button = dict(type=2, style=2, label="", action_set_id="99",
                  emoji=dict(id="123", name="go", animated=False))
    raw = dict(flags=32768, components=[dict(type=1, components=[button])],
               actions={"99": {"actions": []}}, variables="expr", embeds=[], content="", tts=False)
    dc_source = dc.import_json(json.dumps(raw))
    result = dc.compile(dc_source).render("Imported")["components"][0]["components"][0]
    assert result["custom_id"] == "99" and "label" not in result
    raw["actions"]["99"]["actions"].append({"type": 1})
    with pytest.raises(ValueError, match=r"actions\.99\.actions"):
        dc.import_json(json.dumps(raw))


def test_component_scope_and_context():
    source = """
    component Line(who: String, show=true) { if show { text(who) } }
    component Rows(names: List<String>) { for entry in names { Line(who=entry) } }
    message Welcome(first: String, second: String) {
        Rows([first, second])
        Line(first, show=false)
    }
    """
    program = dc.compile(source)
    manual = dc.compile('message Manual { text("Ada") text("Lin") }')
    assert program.render("Welcome", "Ada", "Lin") == manual.render("Manual")
    with pytest.raises(dc.RenderError):
        program.render("Line", "Ada")
    for invalid in [
        "component A { B() } component B { A() }",
        'component A { text("x") } message M { action_row { A() } }',
        'component A { text("x") } modal M { A() }',
        'component A { text(x) } message M(x:String) { A() }',
        'component A(x:String) { text(x) } message M { A(1) }',
    ]:
        with pytest.raises(dc.CompileError):
            dc.compile(invalid)


def test_modules(tmp_path):
    files = {"main.dc": 'import { Line } from "lib.dc" message M { Line() }',
             "lib.dc": 'import { LABEL } from "data.dc" component Line { text(LABEL) }',
             "data.dc": 'const LABEL = "first"'}
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    f = dc.TemplateFile(tmp_path / "main.dc")
    first = f.reload()
    assert first is f.reload()
    assert f.render("M") == dc.compile_project("main.dc", files).render("M")
    path = tmp_path / "data.dc"
    path.rename(tmp_path / "old.dc")
    with pytest.raises(dc.CompileError, match=r"main.dc.*lib.dc.*data.dc"):
        f.reload()
    assert f.last_good is first
    path.write_text('const LABEL = "second"')
    assert f.render("M")["components"][0]["content"] == "second"


def test_json_bytes(tmp_path):
    import json

    p = dc.compile(SOURCE)
    for args in [("李",), (["💎", True],), ({"name": '"\\\n'},)]:
        raw = p.render_json("Hi", *args)
        assert isinstance(raw, bytes)
        assert json.loads(raw) == p.render("Hi", *args)
    with pytest.raises(dc.RenderError):
        p.render_json("Hi")
    with pytest.raises(TypeError):
        p.render_json("Hi", "Ada", show=True)
    file = tmp_path / "card.dc"
    file.write_text(SOURCE, encoding="utf-8")
    assert dc.TemplateFile(file).render_json("Hi", name="Ada") == p.render_json("Hi", "Ada")
