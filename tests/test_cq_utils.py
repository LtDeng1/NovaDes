import pytest
import build123d as bd

from cq_editor.cq_utils import to_compound, is_cq_obj, find_cq_objects, export, make_AIS


def test_to_compound_build123d_shape():
    box = bd.Box(10, 10, 5)
    comp = to_compound(box)
    assert isinstance(comp, bd.Shape)
    assert len(comp.solids()) == 1
    assert len(comp.faces()) == 6


def test_to_compound_build123d_builder():
    with bd.BuildPart() as bp:
        bd.Box(10, 10, 5)
    comp = to_compound(bp)
    assert isinstance(comp, bd.Shape)
    assert len(comp.solids()) == 1


def test_to_compound_empty_list():
    result = to_compound([])
    assert isinstance(result, bd.Compound)
    assert result.solids() == []
    assert result.faces() == []
    assert result.volume == 0


def test_is_cq_obj():
    box = bd.Box(1, 1, 1)
    assert is_cq_obj(box)
    with bd.BuildPart() as bp:
        bd.Box(1, 1, 1)
    assert is_cq_obj(bp)
    assert not is_cq_obj(123)
    assert not is_cq_obj("test")


def test_find_cq_objects():
    box = bd.Box(1, 1, 1)
    res = find_cq_objects({"box": box, "num": 42})
    assert "box" in res
    assert "num" not in res
    assert res["box"].shape is box


def test_make_ais():
    box = bd.Box(1, 1, 1)
    ais, shape = make_AIS(box)
    assert ais is not None
    assert shape is not None


def test_export_build123d(tmp_path):
    box = bd.Box(10, 10, 10)
    stl_file = str(tmp_path / "test.stl")
    step_file = str(tmp_path / "test.step")
    brep_file = str(tmp_path / "test.brep")

    export(box, "stl", stl_file)
    export(box, "step", step_file)
    export(box, "brep", brep_file)

    assert (tmp_path / "test.stl").exists()
    assert (tmp_path / "test.step").exists()
    assert (tmp_path / "test.brep").exists()


def test_export_2d_formats_and_pdf(tmp_path):
    box = bd.Box(10, 20, 5)

    export(box, "svg", str(tmp_path / "test.svg"))
    export(box, "dxf", str(tmp_path / "test.dxf"))
    export(box, "pdf", str(tmp_path / "test.pdf"))

    svg = (tmp_path / "test.svg").read_text(encoding="utf-8")
    dxf = (tmp_path / "test.dxf").read_text(encoding="utf-8", errors="ignore")
    pdf = (tmp_path / "test.pdf").read_bytes()
    pypdf = pytest.importorskip("pypdf")
    text = "\n".join(
        page.extract_text() or ""
        for page in pypdf.PdfReader(str(tmp_path / "test.pdf")).pages
    )
    assert "<svg" in svg
    assert "SECTION" in dxf
    assert pdf.startswith(b"%PDF-1.4")
    assert "FRONT" in text and "TOP" in text
