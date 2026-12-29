from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
from defusedxml import ElementTree as DefusedET

SUPPORTED = {".csv", ".xlsx", ".pdf", ".json", ".txt", ".xml"}
ALLOWED_FOLDERS = ("AgroLog/Processados", "AgroLog/Relatorios", "AgroLog/Temporarios")
SENSITIVE_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|credential|email|e-mail|phone|telefone|cpf|cnpj|address|endereco|nome|name|birth|nascimento|passport|documento|rg)",
    re.I,
)
REDACTIONS = [
    (re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"), "[EMAIL_REDACTED]"),
    (re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), "[CPF_REDACTED]"),
    (re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"), "[CNPJ_REDACTED]"),
    (re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\d{4}[-. ]?\d{4}(?!\d)"), "[PHONE_REDACTED]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*"), r"\1[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[AWS_KEY_REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"), "[GITHUB_TOKEN_REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[API_TOKEN_REDACTED]"),
]
SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|credential)\b(\s*[:=]\s*)[^\s,;]+"
)


def redact_text(value: str) -> str:
    result = SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]", value)
    for pattern, replacement in REDACTIONS:
        result = pattern.sub(replacement, result)
    return result


def redact_object(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            redact_text(str(key)): (
                "[EMAIL_REDACTED]" if re.search(r"email|e-mail", str(key), re.I) else "[PHONE_REDACTED]" if re.search(r"phone|telefone", str(key), re.I) else "[CPF_REDACTED]" if re.search(r"cpf", str(key), re.I) else "[CNPJ_REDACTED]" if re.search(r"cnpj", str(key), re.I) else "[REDACTED]" if SENSITIVE_KEY.search(str(key)) else redact_object(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_object(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_rows(rows: list[list[Any]]) -> list[list[Any]]:
    if not rows:
        return rows
    headers = [str(value or "") for value in rows[0]]
    return [
        [
            "[REDACTED]" if index < len(headers) and SENSITIVE_KEY.search(headers[index])
            else redact_object(cell)
            for index, cell in enumerate(row)
        ]
        for row in rows
    ]


class DownloadsSandbox:
    """Confined, read-limited Downloads access. Mutations are preview-only by default."""

    def __init__(self, root: str | Path, max_bytes: int = 5_000_000,
                 max_files: int = 200, allowed_folders: tuple[str, ...] = ALLOWED_FOLDERS):
        raw_root = Path(root).expanduser()
        raw_root.mkdir(parents=True, exist_ok=True)
        self.root = raw_root.resolve()
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.allowed_folders = frozenset(allowed_folders)
        if max_bytes < 1 or max_files < 1:
            raise ValueError("Sandbox limits must be positive")

    def _relative_candidate(self, relative_path: str | Path) -> Path:
        raw = Path(relative_path)
        if not str(relative_path).strip() or raw.is_absolute() or raw.drive:
            raise PermissionError("Only non-empty relative paths are allowed")
        candidate = self.root / raw
        cursor = self.root
        for part in raw.parts:
            if part in ("", "."):
                continue
            if part == "..":
                raise PermissionError("Path traversal is not allowed")
            cursor = cursor / part
            if cursor.is_symlink():
                raise PermissionError("Symbolic links are not allowed")
        resolved = candidate.resolve(strict=False)
        if not resolved.is_relative_to(self.root):
            raise PermissionError("Path is outside DOWNLOADS_DIR")
        return resolved

    def resolve(self, relative_path: str | Path, *, must_exist: bool = True) -> Path:
        path = self._relative_candidate(relative_path)
        if must_exist and not path.exists():
            raise FileNotFoundError(str(relative_path))
        if must_exist and path.is_symlink():
            raise PermissionError("Symbolic links are not allowed")
        return path

    def validate_file(self, path: Path) -> None:
        """Public validation check ensuring path is a regular supported file within size limits."""
        self._check_file(path)

    def _check_file(self, path: Path) -> None:
        if not path.is_file() or path.is_symlink():
            raise ValueError("Only regular files are supported")
        if path.suffix.lower() not in SUPPORTED:
            raise ValueError(f"Unsupported file type: {path.suffix.lower()}")
        if path.stat().st_size > self.max_bytes:
            raise ValueError("File exceeds configured size limit")

    @staticmethod
    def _safe_path(path: Path, root: Path) -> str:
        return redact_text(path.relative_to(root).as_posix())

    def list_files(self, subfolder: str = "", limit: int = 100) -> list[dict]:
        if not 1 <= limit <= self.max_files:
            raise ValueError(f"limit must be 1..{self.max_files}")
        folder = self.root if not subfolder else self.resolve(subfolder)
        if not folder.is_dir():
            raise NotADirectoryError(subfolder)
        output = []
        for item in sorted(folder.iterdir(), key=lambda path: path.name.casefold()):
            if item.is_symlink():
                continue
            try:
                resolved = item.resolve(strict=True)
                if not resolved.is_relative_to(self.root) or not resolved.is_file():
                    continue
                if resolved.suffix.lower() not in SUPPORTED:
                    continue
                self._check_file(resolved)
            except (OSError, ValueError, PermissionError):
                continue
            output.append({
                "name": redact_text(item.name),
                "relative_path": self._safe_path(resolved, self.root),
                "size_bytes": resolved.stat().st_size,
                "format": resolved.suffix.lower().lstrip("."),
            })
            if len(output) >= limit:
                break
        return output

    def _extract(self, path: Path) -> Any:
        self._check_file(path)
        suffix = path.suffix.lower()
        if suffix == ".txt":
            return redact_text(path.read_text(encoding="utf-8-sig", errors="replace")[:100_000])
        if suffix == ".csv":
            with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
                rows = list(csv.reader(handle))[:501]
            return redact_object({"rows": redact_rows(rows[:500]), "truncated": len(rows) > 500})
        if suffix == ".json":
            return redact_object(json.loads(path.read_text(encoding="utf-8-sig")))
        if suffix == ".xml":
            root = DefusedET.fromstring(path.read_bytes())
            for element in root.iter():
                if SENSITIVE_KEY.search(element.tag):
                    element.text = "[REDACTED]"
                element.attrib = {
                    key: ("[REDACTED]" if SENSITIVE_KEY.search(key) else redact_text(value))
                    for key, value in element.attrib.items()
                }
                if element.text and not SENSITIVE_KEY.search(element.tag):
                    element.text = redact_text(element.text)
            return redact_text(ET.tostring(root, encoding="unicode")[:100_000])
        if suffix == ".xlsx":
            try:
                from openpyxl import load_workbook
            except ImportError as exc:
                raise RuntimeError("Install openpyxl to read XLSX files") from exc
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                result = {}
                for sheet in workbook.worksheets[:10]:
                    rows = [
                        list(row[:40])
                        for row in sheet.iter_rows(min_row=1, max_row=200, values_only=True)
                    ]
                    result[redact_text(sheet.title)] = redact_rows(rows)
                return result
            finally:
                workbook.close()
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError as exc:
                raise RuntimeError("Install pypdf to read PDF files") from exc
            reader = PdfReader(str(path), strict=False)
            pages = [redact_text((page.extract_text() or "")[:20_000]) for page in reader.pages[:30]]
            return {"pages": pages, "page_count": len(reader.pages), "truncated": len(reader.pages) > 30}
        raise ValueError("Unsupported file type")

    def read_file(self, relative_path: str) -> dict:
        path = self.resolve(relative_path)
        data = self._extract(path)
        return {"relative_path": self._safe_path(path, self.root),
                "format": path.suffix.lower()[1:], "content": data,
                "source": "local_downloads_sandbox"}

    def search_files(self, query: str, subfolder: str = "", limit: int = 50) -> list[dict]:
        if not query or not query.strip():
            raise ValueError("query must not be empty")
        if not 1 <= limit <= self.max_files:
            raise ValueError(f"limit must be 1..{self.max_files}")
        results = []
        needle = query.casefold()
        for entry in self.list_files(subfolder, self.max_files):
            if len(results) >= limit:
                break
            try:
                data = self.read_file(entry["relative_path"])["content"]
                content_text = json.dumps(data, ensure_ascii=False, default=str)
            except (OSError, ValueError, PermissionError, RuntimeError, json.JSONDecodeError):
                continue
            hits = [
                {"line": index + 1, "text": redact_text(line[:500])}
                for index, line in enumerate(content_text.splitlines())
                if needle in line.casefold()
            ]
            if hits:
                results.append({"relative_path": entry["relative_path"], "matches": hits[:20]})
        return results

    def organize_file(self, relative_path: str, action: str, *,
                      destination_folder: str | None = None,
                      new_name: str | None = None, confirmar: bool = False) -> dict:
        """Plan a move/rename/delete; mutate only when confirmar=True."""
        source = self.resolve(relative_path)
        self._check_file(source)
        if action not in {"move", "rename", "delete"}:
            raise ValueError("action must be move, rename or delete")
        if action == "move":
            if destination_folder not in self.allowed_folders:
                raise PermissionError("Destination folder is not allowlisted")
            destination = self._relative_candidate(destination_folder)
            target_resolved = (destination / source.name).resolve(strict=False)
            if not target_resolved.is_relative_to(self.root):
                raise PermissionError("Destination is outside DOWNLOADS_DIR")
            plan = {"operation": "move", "from": self._safe_path(source, self.root),
                    "to": self._safe_path(target_resolved, self.root)}
        elif action == "rename":
            if not new_name or Path(new_name).name != new_name or new_name in {".", ".."}:
                raise ValueError("new_name must be a simple filename")
            if Path(new_name).suffix.lower() not in SUPPORTED:
                raise ValueError("new_name must keep a supported file extension")
            target_resolved = (source.parent / new_name).resolve(strict=False)
            if not target_resolved.is_relative_to(self.root):
                raise PermissionError("Destination is outside DOWNLOADS_DIR")
            plan = {"operation": "rename", "from": self._safe_path(source, self.root),
                    "to": self._safe_path(target_resolved, self.root)}
        else:
            plan = {"operation": "delete", "from": self._safe_path(source, self.root), "to": None}
        plan.update({"confirmed": bool(confirmar), "executed": False,
                     "message": "Preview only. Repeat with confirmar=true to execute."})
        if not confirmar:
            return plan
        if action == "move":
            destination.mkdir(parents=True, exist_ok=True)
        if action != "delete" and target_resolved.exists():
            raise FileExistsError("Destination already exists; overwrite is disabled")
        self.resolve(relative_path)
        if action in {"move", "rename"}:
            source.rename(target_resolved)
        else:
            source.unlink()
        plan.update({"executed": True, "message": "Operation completed after explicit confirmation."})
        return plan
