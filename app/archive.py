"""PDFs aus ZIP-Archiven holen (auch aus Unterordnern und verschachtelten ZIPs)."""
import io
import zipfile
from pathlib import PurePosixPath

MAX_PDFS = 500      # höchstens so viele PDFs pro Archiv
MAX_DEPTH = 2       # ZIPs im ZIP bis zu dieser Tiefe öffnen


def pdfs_from_zip(data: bytes, max_file_bytes: int) -> tuple[list[tuple[str, bytes]], list[str]]:
    """Gibt (Liste von (Pfad, PDF-Bytes), Liste übersprungener Dateien mit Grund) zurück.
    Wirft ValueError, wenn das Archiv kein gültiges ZIP ist."""
    pdfs: list[tuple[str, bytes]] = []
    skipped: list[str] = []
    limit_mb = max_file_bytes // (1024 * 1024)

    def walk(blob: bytes, prefix: str, depth: int) -> None:
        try:
            zf = zipfile.ZipFile(io.BytesIO(blob))
        except zipfile.BadZipFile:
            raise ValueError(f"{prefix.rstrip('/') or 'Datei'} ist kein gültiges ZIP-Archiv.")
        for info in zf.infolist():
            name, lower = info.filename, info.filename.lower()
            if info.is_dir() or name.startswith("__MACOSX/") or PurePosixPath(name).name.startswith("._"):
                continue  # Ordner und macOS-Hilfsdateien
            is_zip = lower.endswith(".zip") and depth < MAX_DEPTH
            if not (lower.endswith(".pdf") or is_zip):
                continue
            path = prefix + name
            if info.file_size > max_file_bytes:  # schützt vor übergroßen oder präparierten Archiven
                skipped.append(f"{path} (größer als {limit_mb} MB)")
                continue
            if len(pdfs) >= MAX_PDFS:
                skipped.append(f"{path} (mehr als {MAX_PDFS} PDFs)")
                continue
            try:
                content = zf.read(info)
            except RuntimeError:
                skipped.append(f"{path} (passwortgeschützt)")
                continue
            if is_zip:
                walk(content, path + "/", depth + 1)
            elif content[:5] == b"%PDF-":
                pdfs.append((path, content))
            else:
                skipped.append(f"{path} (kein PDF)")

    walk(data, "", 0)
    return pdfs, skipped
