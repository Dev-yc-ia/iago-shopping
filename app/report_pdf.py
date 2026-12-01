"""Server-side A4 renderer shared by preview and approval."""
import base64
import os
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import ROOT
from .intake import PRACTITIONER_ZONE
from .report_analysis import CONTRACT, by_rules, reported_sections

PRINT = ROOT / "app" / "templates" / "print"
templates = Environment(loader=FileSystemLoader(PRINT), autoescape=select_autoescape(["html"]))
render_slots = BoundedSemaphore(2)


class PdfUnavailable(Exception):
    pass


def make_snapshot(case):
    raw = case["respostas"]
    analysis = by_rules(raw)
    editor = case["conteudo"]
    return {
        "nome": case["aluno_nome"] or case["nome"],
        "catalogo": case["catalogo_versao"],
        "aviso": case["aviso_versao"],
        "origem": "regras_python",
        "contrato": CONTRACT,
        "analise": analysis.model_dump(),
        "relatado": reported_sections(raw),
        "editor": editor,
    }


@lru_cache
def print_assets():
    logo = (ROOT / "anamnese/assets/logo_thiago_escuro.png").read_bytes()
    return base64.b64encode(logo).decode("ascii"), (PRINT / "report.css").read_text(encoding="utf-8-sig")


def chromium_options():
    configured = os.getenv("THIAGO_PDF_CHROME")
    if configured:
        return {"executable_path": configured}
    if os.name == "nt":
        for key in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
            folder = os.getenv(key)
            if folder:
                chrome = Path(folder) / "Google/Chrome/Application/chrome.exe"
                if chrome.is_file():
                    return {"executable_path": str(chrome)}
    return {}


def render_pdf(snapshot, when, draft):
    if not render_slots.acquire(timeout=5):
        raise PdfUnavailable("Geração de PDF ocupada.")
    try:
        from playwright.sync_api import sync_playwright

        logo, css = print_assets()
        issued = when.astimezone(PRACTITIONER_ZONE).strftime("%d/%m/%Y %H:%M")
        html = templates.get_template("first_meeting.html").render(
            report=snapshot, logo=logo, css=css, draft=draft, issued=issued,
        )
        footer = templates.get_template("footer.html").render(issued=issued, draft=draft)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(timeout=12000, **chromium_options())
            try:
                page = browser.new_page(java_script_enabled=False)
                page.route("**/*", lambda route: route.abort())
                page.set_content(html, wait_until="load", timeout=10000)
                pdf = page.pdf(display_header_footer=True, header_template="<span></span>",
                               footer_template=footer, print_background=True, prefer_css_page_size=True)
            finally:
                browser.close()
        if not pdf.startswith(b"%PDF-") or len(pdf) > 5 * 1024 * 1024:
            raise PdfUnavailable("O PDF excedeu o tamanho permitido ou está inválido.")
        return pdf
    except Exception as exc:
        raise PdfUnavailable("Não foi possível gerar o PDF.") from exc
    finally:
        render_slots.release()

