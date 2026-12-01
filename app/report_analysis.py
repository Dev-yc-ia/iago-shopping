"""Local rules and the versioned contract for the future analysis provider."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, model_validator

from anamnese.domain.questionario import QUESTIONS

CONTRACT = "primeiro-encontro-v1"
CATALOG = {q.id: q for q in QUESTIONS}
CONTEXT_IDS = (
    "objetivos.principal", "rotina.treinos", "rotina.periodo", "rotina.sentado",
    "rotina.sono_horas", "rotina.estresse", "dor.atual", "dor.intensidade",
    "dor.mobilidade", "saude.condicao",
)
REPORTED = {
    "Objetivo informado": ("objetivos.principal", "objetivos.outro", "objetivos.prazo"),
    "Rotina e barreiras": ("rotina.treinos", "rotina.periodo", "rotina.sentado",
                          "rotina.sono_horas", "rotina.barreiras"),
    "Histórico relevante": ("saude.condicao", "dor.atual", "dor.intensidade", "dor.mobilidade"),
}
LABELS = {
    "objetivos.principal": "Objetivo principal", "objetivos.outro": "Objetivo descrito",
    "objetivos.prazo": "Prazo esperado", "rotina.treinos": "Treinos atuais",
    "rotina.periodo": "Período preferido", "rotina.sentado": "Tempo sentado por dia",
    "rotina.sono_horas": "Sono por noite", "rotina.barreiras": "Barreiras relatadas",
    "saude.condicao": "Condição diagnosticada relatada", "dor.atual": "Dor atual relatada",
    "dor.intensidade": "Intensidade da dor (0 a 10)", "dor.mobilidade": "Limitação relatada",
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Answer(StrictModel):
    pergunta_id: str
    valor: str | int | float
    unidade: str | None = None

    @model_validator(mode="after")
    def from_catalog(self):
        if self.pergunta_id not in CONTEXT_IDS:
            raise ValueError("Pergunta fora do contexto permitido.")
        q = CATALOG[self.pergunta_id]
        valid = (self.valor in q.options if q.kind == "select" else
                 type(self.valor) in (int, float) and q.minimum <= self.valor <= q.maximum
                 and (q.kind == "number" or int(self.valor) == self.valor))
        if not valid or self.unidade != (q.unit or None):
            raise ValueError("Valor ou unidade incompatível com o catálogo.")
        return self


class AnalysisInput(StrictModel):
    versao: Literal["primeiro-encontro-v1"]
    respostas: list[Answer] = Field(max_length=len(CONTEXT_IDS))

    @model_validator(mode="after")
    def unique_ids(self):
        if len({item.pergunta_id for item in self.respostas}) != len(self.respostas):
            raise ValueError("Perguntas repetidas.")
        return self


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Item(StrictModel):
    texto: Text
    perguntas_ids: list[str] = Field(min_length=1, max_length=len(CONTEXT_IDS))


class Analysis(StrictModel):
    versao: Literal["primeiro-encontro-v1"]
    resumo: list[Item] = Field(max_length=5)
    pontos_a_confirmar: list[Item] = Field(max_length=8)
    plano_inicial: list[Item] = Field(max_length=8)

    @model_validator(mode="after")
    def verify_references(self, info: ValidationInfo):
        allowed = (info.context or {}).get("perguntas_ids", set())
        for item in (*self.resumo, *self.pontos_a_confirmar, *self.plano_inicial):
            refs = set(item.perguntas_ids)
            if not refs <= allowed or len(refs) != len(item.perguntas_ids):
                raise ValueError("Referência inválida para o contexto enviado.")
        return self


def analysis_input(answers):
    # Exclude all free text and identifiers, including values in older data that violate the catalog.
    selected = []
    for key in CONTEXT_IDS:
        value = answers.get(key)
        if value is None:
            continue
        q = CATALOG[key]
        selected.append(Answer(pergunta_id=key, valor=value, unidade=q.unit or None))
    return AnalysisInput(versao=CONTRACT, respostas=selected)


def validate_analysis(payload, context):
    return Analysis.model_validate(payload, context={
        "perguntas_ids": {answer.pergunta_id for answer in context.respostas},
    })


def by_rules(answers):
    context = analysis_input(answers)
    values = {item.pergunta_id: item.valor for item in context.respostas}
    result = {"versao": CONTRACT, "resumo": [], "pontos_a_confirmar": [], "plano_inicial": []}
    if "objetivos.principal" in values:
        result["resumo"].append({"texto": "Objetivo selecionado: " + values["objetivos.principal"],
                                 "perguntas_ids": ["objetivos.principal"]})
        result["plano_inicial"].append({"texto": "Combinar uma prioridade realista para o primeiro encontro.",
                                       "perguntas_ids": ["objetivos.principal"]})
    if "rotina.treinos" in values:
        result["pontos_a_confirmar"].append({"texto": "Confirmar a frequência atual, a disponibilidade e as barreiras.",
                                            "perguntas_ids": ["rotina.treinos"]})
    if values.get("dor.atual") == "Sim" or values.get("dor.mobilidade") == "Sim":
        refs = [key for key in ("dor.atual", "dor.mobilidade") if values.get(key) == "Sim"]
        result["pontos_a_confirmar"].append({"texto": "Conversar sobre o desconforto ou a limitação relatada e o que precisa de confirmação.",
                                            "perguntas_ids": refs})
    if values.get("saude.condicao") == "Sim":
        result["pontos_a_confirmar"].append({"texto": "Confirmar se há orientações de saúde que o aluno queira compartilhar.",
                                            "perguntas_ids": ["saude.condicao"]})
    return validate_analysis(result, context)


def display_value(value, question):
    if value is None or value == "":
        return "Não informado"
    if question.kind == "date":
        return "/".join(value.split("-")[::-1])
    shown = str(value).replace(".", ",") if type(value) in (int, float) else value
    return f"{shown} {question.unit}" if question.unit else shown


def reported_sections(answers):
    return {title: [(LABELS[key], display_value(answers.get(key), CATALOG[key]))
                    for key in keys if key not in ("objetivos.outro", "objetivos.prazo") or answers.get(key)]
            for title, keys in REPORTED.items()}

