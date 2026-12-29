import json
import pytest
from arquivos_baixados_mcp.sandbox import DownloadsSandbox


def test_list_read_search_and_redaction(tmp_path):
    (tmp_path / "invoice.json").write_text(json.dumps({
        "email": "joao@example.com", "api_key": "super-secret-token", "lot": "LOT-1"
    }), encoding="utf-8")
    box = DownloadsSandbox(tmp_path)
    assert box.list_files()[0]["name"] == "invoice.json"
    result = box.read_file("invoice.json")
    assert result["source"] == "local_downloads_sandbox"
    assert "joao@example.com" not in str(result["content"])
    assert result["content"]["api_key"] == "[REDACTED]"
    assert box.search_files("LOT-1")


def test_parent_traversal_and_absolute_paths_are_rejected(tmp_path):
    (tmp_path.parent / "outside.txt").write_text("private", encoding="utf-8")
    box = DownloadsSandbox(tmp_path)
    with pytest.raises(PermissionError):
        box.read_file("../outside.txt")
    with pytest.raises(PermissionError):
        box.resolve(str(tmp_path / "outside.txt"))


def test_file_size_limit(tmp_path):
    (tmp_path / "large.txt").write_text("123456789", encoding="utf-8")
    box = DownloadsSandbox(tmp_path, max_bytes=4)
    with pytest.raises(ValueError):
        box.read_file("large.txt")


def test_unsupported_file_type(tmp_path):
    (tmp_path / "archive.zip").write_bytes(b"PK")
    with pytest.raises(ValueError):
        DownloadsSandbox(tmp_path).read_file("archive.zip")


def test_move_is_preview_only_until_confirmation(tmp_path):
    (tmp_path / "romaneio.txt").write_text("peso", encoding="utf-8")
    box = DownloadsSandbox(tmp_path)
    preview = box.organize_file("romaneio.txt", "move", destination_folder="AgroLog/Processados")
    assert preview["executed"] is False
    assert (tmp_path / "romaneio.txt").exists()
    done = box.organize_file("romaneio.txt", "move",
                             destination_folder="AgroLog/Processados", confirmar=True)
    assert done["executed"] is True
    assert (tmp_path / "AgroLog/Processados/romaneio.txt").exists()


def test_delete_requires_explicit_confirmation(tmp_path):
    (tmp_path / "to-delete.txt").write_text("review", encoding="utf-8")
    box = DownloadsSandbox(tmp_path)
    preview = box.organize_file("to-delete.txt", "delete")
    assert preview["executed"] is False
    assert (tmp_path / "to-delete.txt").exists()
    done = box.organize_file("to-delete.txt", "delete", confirmar=True)
    assert done["executed"] is True
    assert not (tmp_path / "to-delete.txt").exists()


def test_reject_unapproved_move_folder(tmp_path):
    (tmp_path / "x.txt").write_text("x", encoding="utf-8")
    with pytest.raises(PermissionError):
        DownloadsSandbox(tmp_path).organize_file("x.txt", "move", destination_folder="../outside")


def test_external_junction_is_rejected_or_skipped(tmp_path):
    import subprocess
    import shutil
    outside = tmp_path.parent / "external-target"
    outside.mkdir()
    (outside / "secret.txt").write_text("private", encoding="utf-8")
    junction = tmp_path / "outside-link"
    if not shutil.which("cmd"):
        pytest.skip("Windows directory junction creation unavailable on this OS")
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
                            capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip("Directory junction creation unavailable")
    try:
        box = DownloadsSandbox(tmp_path)
        with pytest.raises(PermissionError):
            box.read_file("outside-link/secret.txt")
        assert box.list_files() == []
    finally:
        subprocess.run(["cmd", "/c", "rmdir", str(junction)], capture_output=True)
        shutil.rmtree(outside, ignore_errors=True)
def test_sensitive_columns_and_secret_assignments_are_redacted(tmp_path):
    (tmp_path / "people.csv").write_text("nome,email,quantity\nAna,ana@example.invalid,5\n", encoding="utf-8")
    (tmp_path / "config.txt").write_text("api_key=super-secret password: hidden", encoding="utf-8")
    box = DownloadsSandbox(tmp_path)
    csv_content = json.dumps(box.read_file("people.csv")["content"])
    assert "Ana" not in csv_content and "ana@example.invalid" not in csv_content
    text_content = box.read_file("config.txt")["content"]
    assert "super-secret" not in text_content and "hidden" not in text_content


def test_csv_xlsx_pdf_and_xml_formats_are_readable_and_redacted(tmp_path):
    from openpyxl import Workbook
    from pypdf import PdfWriter
    (tmp_path / "data.csv").write_text("nome,email,quantity\nAna,ana@example.invalid,7\n", encoding="utf-8")
    (tmp_path / "data.xml").write_text("<record><name>Ana</name><email>ana@example.invalid</email><crop>soja</crop></record>", encoding="utf-8")
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["nome", "crop", "quantity"])
    sheet.append(["Ana", "milho", 9])
    workbook.save(tmp_path / "data.xlsx")
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with (tmp_path / "data.pdf").open("wb") as stream:
        writer.write(stream)
    box = DownloadsSandbox(tmp_path)
    assert "Ana" not in json.dumps(box.read_file("data.csv")["content"])
    assert "soja" in box.read_file("data.xml")["content"]
    assert "Ana" not in json.dumps(box.read_file("data.xlsx")["content"])
    assert box.read_file("data.pdf")["content"]["page_count"] == 1
    assert {item["format"] for item in box.list_files()} >= {"csv", "xml", "xlsx", "pdf"}


def test_rename_preview_does_not_change_file(tmp_path):
    (tmp_path / "before.txt").write_text("fixture", encoding="utf-8")
    box = DownloadsSandbox(tmp_path)
    plan = box.organize_file("before.txt", "rename", new_name="after.txt")
    assert plan["executed"] is False
    assert (tmp_path / "before.txt").exists()
    assert not (tmp_path / "after.txt").exists()


def test_xml_entity_expansion_is_rejected(tmp_path):
    from defusedxml.common import EntitiesForbidden
    (tmp_path / "hostile.xml").write_text(
        "<!DOCTYPE data [<!ENTITY secret 'hidden'>]><data>&secret;</data>", encoding="utf-8"
    )
    with pytest.raises(EntitiesForbidden):
        DownloadsSandbox(tmp_path).read_file("hostile.xml")
