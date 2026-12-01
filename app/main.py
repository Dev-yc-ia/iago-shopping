import json
import secrets
import subprocess
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.middleware.trustedhost import TrustedHostMiddleware

from anamnese.domain.questionario import SECTIONS

from . import auth, db, intake, report_analysis, report_db, report_pdf, assessment, assessment_db, assessment_pdf
from .config import ROOT, origin

app = FastAPI(title="Thiago Personal", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=list({
    urlsplit(origin()).hostname, "127.0.0.1", "localhost",
}))
app.mount("/static", StaticFiles(directory=ROOT / "app/static"), name="static")
templates = Jinja2Templates(directory=ROOT / "app/templates")
limits = auth.AttemptLimit()
submission_limits = auth.AttemptLimit()
validation_limits = auth.AttemptLimit(per_key=60)
pdf_limits = auth.AttemptLimit(per_key=30)
SESSION = "thiago_session"
CSRF = "thiago_csrf"
VERIFIER = "thiago_pkce"
RECOVERY = "thiago_recovery"
STEPS = tuple(title.split(" e ")[0] if index in (1, 3, 4) else title
              for index, title in enumerate(SECTIONS))


@app.middleware("http")
async def response_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'"
    )
    if not request.url.path.startswith(("/static/", "/marca/")):
        response.headers["Cache-Control"] = "no-store"
    return response


def set_cookie(response, name, value, age, path="/"):
    response.set_cookie(name, value, max_age=age, path=path, httponly=True,
                        secure=origin().startswith("https://"), samesite="lax")


def render(request, template, status=200, **context):
    token = request.cookies.get(CSRF) or auth.new_token()
    response = templates.TemplateResponse(
        request=request, name=template, context={"csrf": token, **context}, status_code=status,
    )
    if not request.cookies.get(CSRF):
        set_cookie(response, CSRF, token, 3600)
    return response


def check_csrf(request: Request, csrf: str = Form(..., max_length=100)):
    verify_csrf(request, csrf)


def verify_csrf(request, csrf):
    expected = request.cookies.get(CSRF, "")
    source = request.headers.get("origin")
    if not expected or not expected.isascii() or not csrf.isascii() or not secrets.compare_digest(csrf, expected):
        raise HTTPException(403, "Sessão de formulário inválida. Reabra a página.")
    if source is not None and source != origin():
        raise HTTPException(403, "Origem inválida.")


def redirect(path):
    return RedirectResponse(path, status_code=303)


def private_user(request: Request):
    token = request.cookies.get(SESSION)
    if token:
        return db.active_session(token)
    return None


def rate_check(request, action, email="", *, limiter=limits):
    ip = request.client.host if request.client else ""
    if not limiter.allow(action, ip, email):
        raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos.",
                            headers={"Retry-After": "300"})


@app.exception_handler(SQLAlchemyError)
@app.exception_handler(RuntimeError)
@app.exception_handler(auth.AuthUnavailable)
async def unavailable(request, exc):
    return render(request, "message.html", 503, title="Serviço indisponível",
                  message="Tente novamente em alguns instantes.")


@app.exception_handler(RequestValidationError)
async def invalid_form(request, exc):
    return render(request, "message.html", 422, title="Revise o formulário",
                  message="Confira os campos preenchidos e tente novamente.")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "thiago-personal"}


@app.get("/marca/{filename}")
def branding(filename: str):
    if filename not in {"fundo_tela_thiago.png", "logo_thiago.png", "logo_thiago_escuro.png"}:
        raise HTTPException(404)
    return FileResponse(ROOT / "anamnese/assets" / filename, media_type="image/png")


@app.get("/")
def home(request: Request):
    return render(request, "home.html", steps=STEPS, questions=intake.QUESTIONS,
                  catalog_version=intake.VERSION, notice_version=intake.NOTICE_VERSION,
                  text_limits=intake.TEXT_LIMITS, today=intake.today())


@app.get("/api/anamnese/csrf")
def intake_csrf(request: Request):
    token = request.cookies.get(CSRF) or auth.new_token()
    response = JSONResponse({"csrf": token})
    set_cookie(response, CSRF, token, 3600)
    return response


async def intake_payload(request):
    csrf = request.headers.get("x-csrf-token", "")
    if len(csrf) > 100 or request.headers.get("origin") != origin():
        raise HTTPException(403, "Origem ou sessão do formulário inválida.")
    verify_csrf(request, csrf)
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Formato do formulário inválido.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > intake.MAX_BODY:
            raise HTTPException(413, "O formulário excede o tamanho permitido.")
        body.extend(chunk)
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        raise HTTPException(400, "Formulário inválido.") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("answers"), dict):
        raise HTTPException(400, "Formulário inválido.")
    return payload


@app.post("/api/anamnese/validar")
async def validate_intake(request: Request):
    rate_check(request, "validate_intake", limiter=validation_limits)
    payload = await intake_payload(request)
    section = payload.get("section")
    if section is not None and (type(section) is not int or not 0 <= section < len(STEPS)):
        raise HTTPException(400, "Etapa inválida.")
    errors, warnings = intake.validation_feedback(payload["answers"], section)
    return JSONResponse({"errors": errors, "warnings": warnings}, status_code=422 if errors else 200)


@app.post("/api/anamnese")
async def submit_intake(request: Request):
    rate_check(request, "submit_intake", limiter=submission_limits)
    payload = await intake_payload(request)
    if payload.get("catalog_version") != intake.VERSION or payload.get("notice_version") != intake.NOTICE_VERSION:
        raise HTTPException(409, "O formulário ou o aviso foi atualizado. Abra a versão atual antes de enviar.")
    key = payload.get("key")
    try:
        if not isinstance(key, str) or len(key) != 36:
            raise ValueError
        key = UUID(key)
        if key.version != 4:
            raise ValueError
    except ValueError:
        raise HTTPException(400, "Identificador de envio inválido.") from None
    answers, errors = intake.check_answers(payload["answers"])
    if payload.get("notice_accepted") is not True:
        errors["aviso"] = "Confirme a leitura do aviso para enviar."
    if errors:
        return JSONResponse({"errors": errors}, status_code=422)
    try:
        matched = await run_in_threadpool(db.receive_anamnese, key, answers)
    except (SQLAlchemyError, RuntimeError):
        raise HTTPException(503, "Envio indisponível agora. Suas respostas continuam nesta página. Tente novamente.") from None
    if not matched:
        raise HTTPException(409, "Este envio já foi confirmado com outras respostas. Confira o conteúdo antes de tentar novamente.")
    return {"status": "recebida"}


@app.get("/login")
def login_page(request: Request):
    return render(request, "auth.html", mode="login", title="Área profissional")


@app.post("/login", dependencies=[Depends(check_csrf)])
def login(request: Request, email: str = Form(..., max_length=254),
          password: str = Form(..., max_length=1024)):
    email = email.strip()
    rate_check(request, "login", email)
    uid, seconds = auth.identity(auth.password_login(email, password))
    if not uid or seconds <= 0 or not db.professional(uid):
        return render(request, "auth.html", 401, mode="login", title="Área profissional",
                      error="Não foi possível entrar com essas credenciais.")
    token = auth.new_token()
    db.create_session(token, uid, seconds, request.cookies.get(SESSION, ""))
    response = redirect("/relatorios")
    set_cookie(response, SESSION, token, seconds)
    set_cookie(response, CSRF, auth.new_token(), 3600)
    return response


@app.post("/logout", dependencies=[Depends(check_csrf)])
def logout(request: Request):
    token = request.cookies.get(SESSION)
    if token:
        db.end_session(token)
    response = redirect("/login")
    response.delete_cookie(SESSION)
    response.delete_cookie(CSRF)
    return response


@app.get("/login/recuperar")
def recover_page(request: Request):
    return render(request, "auth.html", mode="recover", title="Recuperar acesso")


@app.post("/login/recuperar", dependencies=[Depends(check_csrf)])
def recover(request: Request, tasks: BackgroundTasks, email: str = Form(..., max_length=254)):
    email = email.strip().lower()
    rate_check(request, "recovery", email)
    verifier = auth.new_token()
    auth.recovery_cipher()
    if db.recovery_allowed(email):
        tasks.add_task(auth.send_recovery, email, verifier)
    response = render(request, "message.html", title="Confira seu e-mail",
                      message="Se o endereço estiver autorizado, você receberá um link. Abra-o neste mesmo navegador.")
    set_cookie(response, VERIFIER, verifier, 900, "/login/retorno")
    return response


@app.get("/login/retorno")
def recovery_callback(request: Request, code: str = ""):
    rate_check(request, "callback")
    verifier = request.cookies.get(VERIFIER)
    response = redirect("/login/recuperar")
    if verifier and 0 < len(code) <= 512:
        result = auth.recovery_exchange(code, verifier)
        uid, seconds = auth.identity(result)
        if uid and seconds > 0 and result.get("access_token") and db.professional(uid):
            response = redirect("/login/nova-senha")
            set_cookie(response, RECOVERY, auth.seal_recovery(uid, result["access_token"]),
                       min(300, seconds), "/login/nova-senha")
    response.delete_cookie(VERIFIER, path="/login/retorno")
    return response


@app.get("/login/nova-senha")
def password_page(request: Request):
    if not auth.open_recovery(request.cookies.get(RECOVERY, "")):
        return redirect("/login/recuperar")
    return render(request, "auth.html", mode="reset", title="Definir nova senha")


@app.post("/login/nova-senha", dependencies=[Depends(check_csrf)])
def reset_password(request: Request, password: str = Form(..., min_length=8, max_length=128)):
    rate_check(request, "reset")
    recovery = auth.open_recovery(request.cookies.get(RECOVERY, ""))
    if not recovery or not db.professional(recovery[0]):
        return redirect("/login/recuperar")
    uid, access_token = recovery
    db.end_professional_sessions(uid)
    if auth.recovery_finish(access_token, password) is None:
        return render(request, "auth.html", 400, mode="reset", title="Definir nova senha",
                      error="Não foi possível alterar a senha. Confira os requisitos ou solicite outro link.")
    db.end_professional_sessions(uid)
    response = redirect("/login")
    response.delete_cookie(RECOVERY, path="/login/nova-senha")
    response.delete_cookie(SESSION)
    return response


@app.get("/relatorios")
def reports(request: Request, user=Depends(private_user)):
    if not user:
        return redirect("/login")
    return report_queue(request, "")


def report_queue(request, busca):
    return render(request, "private.html", title="Relatórios", area="reports",
                  receipts=db.recent_anamneses(busca.strip()), busca=busca)


@app.get("/acompanhamento")
def follow_up(request: Request, aluno: UUID | None = None, user=Depends(private_user)):
    if not user:
        return redirect("/login")
    students, rows = assessment_db.history(aluno)
    if aluno and all(row["id"] != aluno for row in students):
        raise HTTPException(404)
    return render(request, "assessments.html", title="Acompanhamento", area="follow",
                  students=students, rows=rows, aluno=aluno)

def report_user(user=Depends(private_user)):
    if not user:
        raise HTTPException(303, headers={"Location": "/login"})
    return user


@app.post("/relatorios/busca", dependencies=[Depends(check_csrf)])
def search_reports(request: Request, busca: str = Form("", max_length=150), user=Depends(report_user)):
    return report_queue(request, busca.replace("\x00", ""))


def report_page(request, ficha, *, student_query="", error=None, status=200, editor=None, revision=None,
                expected_student=None):
    try:
        case, students, versions = report_db.load_case(ficha, student_query)
    except report_db.ReportError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except (SQLAlchemyError, RuntimeError):
        if editor is None:
            raise
        return render(request, "report_retry.html", 503, title="Recuperar edição",
                      area="reports", ficha=ficha, editor=editor, revision=revision,
                      expected_student=expected_student, error=error)
    return render(request, "report_case.html", status, title="Primeiro encontro", area="reports",
                  case=case, students=students, versions=versions, ficha=ficha, error=error,
                  editor=case["conteudo"] if editor is None else editor,
                  revision=case["revisao"] if revision is None else revision,
                  expected_student=case["aluno_id"] if editor is None else expected_student,
                  student_query=student_query, snapshot=report_pdf.make_snapshot(case),
                  questions=report_analysis.CATALOG, display_value=report_analysis.display_value,
                  zone=intake.PRACTITIONER_ZONE)


@app.get("/relatorios/{ficha}")
def report_detail(request: Request, ficha: UUID, user=Depends(report_user)):
    return report_page(request, ficha)


@app.post("/relatorios/{ficha}/buscar-aluno", dependencies=[Depends(check_csrf)])
def search_students(request: Request, ficha: UUID, aluno: str = Form("", max_length=150),
                    user=Depends(report_user)):
    return report_page(request, ficha, student_query=aluno.replace("\x00", "").strip())


@app.post("/relatorios/{ficha}/aluno", dependencies=[Depends(check_csrf)])
def report_student(request: Request, ficha: UUID, user=Depends(report_user),
                   aluno: UUID | None = Form(None), novo_nome: str = Form("", max_length=300),
                   revisao: int = Form(..., ge=0)):
    try:
        if "\x00" in novo_nome or (aluno and novo_nome.strip()):
            raise report_db.ReportError("Escolha um aluno existente ou informe um novo nome.", 422)
        report_db.link_student(ficha, aluno, novo_nome.strip(), user, revisao)
    except report_db.ReportError as exc:
        return report_page(request, ficha, error=str(exc), status=exc.status)
    return redirect(f"/relatorios/{ficha}")


def pdf_download(data, filename):
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.post("/relatorios/{ficha}/edicao", dependencies=[Depends(check_csrf)])
def report_edit(request: Request, ficha: UUID, user=Depends(report_user),
                revisao: int = Form(..., ge=0), acao: str = Form(...),
                proposta: str = Form("", max_length=6000), justificativa: str = Form("", max_length=6000),
                passos: str = Form("", max_length=6000), notas: str = Form("", max_length=6000),
                sugestoes: bool = Form(False), confirmar: bool = Form(False),
                aluno_atual: UUID | None = Form(None)):
    editor = {"proposta": proposta.strip(), "justificativa": justificativa.strip(),
              "passos": passos.strip(), "notas": notas.strip(), "sugestoes": sugestoes}
    saved_revision = revisao
    try:
        if acao not in {"save", "preview", "approve"} or any(
            "\x00" in value for value in (proposta, justificativa, passos, notas)
        ):
            raise report_db.ReportError("Revise os dados da edição.", 422)
        if acao == "approve" and not confirmar:
            raise report_db.ReportError("Confirme a aprovação explícita antes de gerar a versão final.", 422)
        if acao == "preview":
            rate_check(request, "report_pdf", limiter=pdf_limits)
        case = report_db.prepare(ficha, revisao, editor, user, acao, aluno_atual)
        if acao == "save":
            return redirect(f"/relatorios/{ficha}")
        saved_revision = case["revisao"]
        when = datetime.now(timezone.utc)
        if acao == "preview":
            return pdf_download(report_pdf.render_pdf(report_pdf.make_snapshot(case), when, draft=True),
                                "primeiro-encontro-rascunho.pdf")
        if not report_db.version_exists(ficha, saved_revision):
            snapshot = report_pdf.make_snapshot(case)
            pdf = report_pdf.render_pdf(snapshot, when, draft=False)
            report_db.approve(ficha, saved_revision, user, when, snapshot, pdf)
    except report_db.ReportError as exc:
        return report_page(request, ficha, error=str(exc), status=exc.status,
                           editor=editor, revision=saved_revision, expected_student=aluno_atual)
    except (report_pdf.PdfUnavailable, SQLAlchemyError, RuntimeError):
        return report_page(request, ficha, status=503, editor=editor, revision=saved_revision,
                           expected_student=aluno_atual,
                           error="Não foi possível concluir a operação. Sua edição está disponível para tentar novamente.")
    return redirect(f"/relatorios/{ficha}#versoes")


@app.get("/relatorios/{ficha}/versoes/{revisao}/pdf")
def download_report(ficha: UUID, revisao: int, user=Depends(report_user)):
    pdf = report_db.download(ficha, revisao)
    if pdf is None:
        raise HTTPException(404, "Versão não encontrada.")
    return pdf_download(pdf, f"primeiro-encontro-r{revisao}.pdf")


def assessment_page(request, aluno, key, *, row=None, values=None, errors=None,
                    status=200, revision=None, suggestions=None, message=""):
    history = assessment_db.versions(aluno, key) if row else []
    if values is None:
        values = assessment.form_values(row["conteudo"]) if row else {"data": intake.today().isoformat()}
    if revision is None:
        revision = row["revisao"] if row else 0
    return render(request, "assessment.html", status, title="Avaliação", area="follow",
                  aluno=aluno, key=key, row=row, history=history, values=values, errors=errors or {},
                  revision=revision, catalog=assessment, suggestions=suggestions or {},
                  message=message, today=intake.today())


@app.get("/acompanhamento/{aluno}/nova")
def new_assessment(request: Request, aluno: UUID, user=Depends(report_user)):
    students, _ = assessment_db.history(None)
    if all(row["id"] != aluno for row in students):
        raise HTTPException(404)
    return assessment_page(request, aluno, uuid4())


@app.get("/acompanhamento/{aluno}/{key}")
def open_assessment(request: Request, aluno: UUID, key: UUID, revisao: int | None = None,
                    user=Depends(report_user)):
    row = assessment_db.load(aluno, key, revisao)
    if not row:
        raise HTTPException(404)
    return assessment_page(request, aluno, key, row=row, suggestions=row["conteudo"].get("sugestoes"),
                           message=row["conteudo"].get("leitura", ""))


@app.get("/acompanhamento/{aluno}/{key}/{revision}/laudo")
def assessment_original(aluno: UUID, key: UUID, revision: int, visualizar: bool = False,
                        user=Depends(report_user)):
    data = assessment_db.original(aluno, key, revision)
    if data is None:
        raise HTTPException(404)
    if not visualizar:
        return pdf_download(data, "laudo-bioimpedancia.pdf")
    try:
        return Response(assessment_pdf.raster(data), media_type="image/png")
    except (OSError, subprocess.SubprocessError):
        raise HTTPException(503, "Prévia indisponível. Baixe o original pelo link da avaliação.") from None


async def limited_assessment_stream(request):
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > assessment.MAX_PDF + 256 * 1024:
            raise MultiPartException("O laudo deve ter até 5 MiB.")
        yield chunk


@app.post("/acompanhamento/{aluno}/{key}")
async def save_assessment(request: Request, aluno: UUID, key: UUID, user=Depends(report_user)):
    if request.headers.get("origin") != origin():
        raise HTTPException(403)
    try:
        form = await MultiPartParser(request.headers, limited_assessment_stream(request),
                                     max_files=1, max_fields=250).parse()
    except MultiPartException:
        raise HTTPException(400, "Envie um formulário válido com PDF de até 5 MiB.") from None
    try:
        values = {name: val for name, val in form.items() if isinstance(val, str)}
        verify_csrf(request, values.get("csrf", ""))
        action = values.get("acao")
        if action not in {"save", "confirm", "extract"}:
            raise HTTPException(422)
        raw_revision = values.get("revisao", "")
        if not raw_revision.isascii() or not raw_revision.isdecimal() or len(raw_revision) > 9:
            raise HTTPException(422)
        revision = int(raw_revision)
        students, _ = await run_in_threadpool(assessment_db.history, None)
        if all(row["id"] != aluno for row in students):
            raise HTTPException(404)
        row = await run_in_threadpool(assessment_db.load, aluno, key)
        content, errors = assessment.parse(values, action == "confirm")
        file = form.get("laudo")
        data = None
        extracted = (row["conteudo"].get("sugestoes", {}) if row else {})
        message = (row["conteudo"].get("leitura", "") if row else "")
        if isinstance(file, UploadFile) and file.filename:
            data = await file.read(assessment.MAX_PDF + 1)
            try:
                if file.content_type != "application/pdf" or len(data) > assessment.MAX_PDF:
                    raise ValueError("Selecione um PDF de até 5 MiB.")
                extracted, message = await run_in_threadpool(assessment_pdf.extract, data)
            except ValueError as exc:
                errors["laudo"] = str(exc)
        elif action == "extract":
            errors["laudo"] = "Selecione o PDF para extrair sugestões."
        for item in content["medicoes"]:
            if item["fonte"] == "laudo" and (data is not None or not (row and row["anexo"])):
                errors[item["indicador"]] = "Salve o novo laudo e confira a origem antes de registrar esta medida."
        if not errors:
            content.update(sugestoes=extracted, leitura=message)
            try:
                await run_in_threadpool(assessment_db.save, aluno, key, revision, content, user,
                                        "confirmada" if action == "confirm" else "rascunho", data)
                return redirect(f"/acompanhamento/{aluno}/{key}")
            except assessment_db.AssessmentConflict:
                errors["form"] = "A avaliação mudou ou já foi confirmada. Abra a revisão mais recente antes de editar."
            except (SQLAlchemyError, RuntimeError):
                errors["form"] = "Não foi possível gravar. Confira os valores e tente novamente."
        if data is not None:
            errors.setdefault("laudo", "Selecione o arquivo novamente antes de reenviar.")
        return await run_in_threadpool(lambda: assessment_page(
            request, aluno, key, row=row, values=values, errors=errors,
            status=409 if "form" in errors else 422, revision=revision, suggestions=extracted, message=message,
        ))
    finally:
        await form.close()

