"""Local Poppler extraction and isolated raster preview of private reports."""
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
from threading import BoundedSemaphore

from .assessment import BIO

slots = BoundedSemaphore(2)


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def suggestions(text):
    result = {}
    for key, (name, unit) in BIO.items():
        pattern = rf"(?m)^[ \t]*{re.escape(normalized(name))}[ \t]*[:=]?[ \t]*([0-9]{{1,6}}(?:[.,][0-9]{{1,6}})?)[ \t]*{re.escape(unit.casefold())}[ \t]*$"
        values = {v.replace(",", ".") for v in re.findall(pattern, normalized(text))}
        if len(values) == 1:
            result["bio_" + key] = values.pop()
    return result


def executable(name):
    folder = os.getenv("THIAGO_POPPLER_DIR")
    if folder and name.startswith("pdf"):
        return Path(folder) / (name + (".exe" if os.name == "nt" else ""))
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt" and name.startswith("pdf"):
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git/mingw64/bin" / (name + ".exe")
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(name)


def run(name, args, data):
    with slots:
        output = subprocess.run([executable(name), *args], input=data, capture_output=True,
                                timeout=12, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return output.stdout


def raster(pdf):
    return run("pdftoppm", ["-f", "1", "-l", "1", "-scale-to", "1400", "-singlefile", "-png", "-"], pdf)


def extract(pdf):
    if not pdf.startswith(b"%PDF-") or b"%%EOF" not in pdf[-2048:]:
        raise ValueError("Selecione um PDF válido.")
    try:
        text = run("pdftotext", ["-f", "1", "-l", "10", "-layout", "-enc", "UTF-8", "-", "-"], pdf)
    except OSError:
        try:
            raster(pdf)
        except subprocess.CalledProcessError:
            raise ValueError("Não foi possível abrir o PDF. Confira se está íntegro e sem senha.") from None
        except (OSError, subprocess.TimeoutExpired):
            pass
        return {}, "Extração indisponível. Instale Poppler ou preencha manualmente."
    except subprocess.TimeoutExpired:
        return {}, "A leitura demorou demais. Preencha manualmente."
    except subprocess.CalledProcessError:
        raise ValueError("Não foi possível abrir o PDF. Confira se está íntegro e sem senha.") from None
    values = suggestions(text.decode("utf-8", errors="replace"))
    if values:
        return values, ""
    if not text.strip() and os.getenv("THIAGO_PDF_OCR", "").lower() == "true":
        try:
            ocr = run("tesseract", ["stdin", "stdout", "-l", "por"], raster(pdf))
            values = suggestions(ocr.decode("utf-8", errors="replace"))
        except (OSError, subprocess.SubprocessError):
            pass
        if values:
            return values, "Sugestões por OCR da primeira página. Confira com o original."
    return {}, "Nenhum campo inequívoco encontrado. Preencha manualmente."

