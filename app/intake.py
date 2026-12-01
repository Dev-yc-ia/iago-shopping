"""Adapter between browser values and the shared questionnaire domain."""
import json
import re
from datetime import date, datetime
from hashlib import sha256
from zoneinfo import ZoneInfo

from anamnese.domain.questionario import QUESTIONS, VERSION, visible
from anamnese.domain.schemas import clean, validate, warnings

NOTICE_VERSION = "homologacao-web-v1"
MAX_BODY = 96 * 1024
TEXT_LIMITS = {"text": 300, "textarea": 1500}
PRACTITIONER_ZONE = ZoneInfo("America/Sao_Paulo")
EARLIEST_DATE = date(1900, 1, 1)
DECIMAL = re.compile(r"^[+-]?[0-9]+(?:[.,][0-9]+)?$")
ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def today():
    return datetime.now(PRACTITIONER_ZONE).date()


def parse_value(question, value):
    if value is None or value == "":
        return None
    kind = question.kind
    if kind in TEXT_LIMITS or kind == "select":
        limit = TEXT_LIMITS.get(kind, 300)
        if not isinstance(value, str) or len(value) > limit or "\x00" in value:
            raise ValueError(f"Informe um texto de até {limit} caracteres.")
        # JSON escapes can introduce unpaired surrogates that PostgreSQL rejects.
        value.encode("utf-8")
        return value.strip().replace("\r\n", "\n").replace("\r", "\n")
    if kind == "date":
        if isinstance(value, str) and ISO_DATE.fullmatch(value):
            try:
                parsed = date.fromisoformat(value)
                if EARLIEST_DATE <= parsed <= today():
                    return parsed
            except ValueError:
                pass
        raise ValueError("Informe uma data válida entre 01/01/1900 e hoje.")
    if isinstance(value, str) and len(value) <= 32 and DECIMAL.fullmatch(value.strip()):
        value = float(value.strip().replace(",", "."))
    if type(value) not in (int, float) or not question.minimum <= value <= question.maximum:
        raise ValueError(f"Informe um valor entre {question.minimum} e {question.maximum}.")
    return int(value) if int(value) == value else value


def check_answers(raw, section=None):
    answers, errors = {}, {}
    for question in QUESTIONS:
        if (section is not None and question.section != section) or not visible(question, answers):
            continue
        try:
            answers[question.id] = parse_value(question, raw.get(question.id))
        except ValueError as exc:
            errors[question.id] = (
                "Informe um texto válido." if isinstance(exc, UnicodeError) else str(exc)
            )
    errors = {**validate(answers, section), **errors}
    snapshot = {
        key: value.isoformat() if isinstance(value, date) else value
        for key, value in clean(answers).items()
    }
    return snapshot, errors


def receipt_digest(answers):
    payload = json.dumps([VERSION, NOTICE_VERSION, answers], ensure_ascii=False,
                         separators=(",", ":"), sort_keys=True)
    return sha256(payload.encode("utf-8")).hexdigest()


def validation_feedback(answers, section):
    snapshot, errors = check_answers(answers, section)
    return errors, warnings(snapshot) if section is None and not errors else []

