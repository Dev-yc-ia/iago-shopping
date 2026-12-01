"""Measurement catalog and form normalization for longitudinal comparisons."""
import re
from datetime import date
from decimal import Decimal

from .intake import today

FOLDS = ("Peitoral", "Tríceps", "Bíceps", "Abdômen", "Coxa", "Panturrilha", "Cintura")
BIO = {
    "peso": ("Peso", "kg"),
    "musculo": ("Massa muscular esquelética", "kg"),
    "gordura": ("Massa de gordura", "kg"),
    "percentual": ("Percentual de gordura", "%"),
    "massa_livre": ("Massa livre de gordura", "kg"),
    "agua": ("Água corporal total", "L"),
}
FIELDS = {
    "dobras": [(f"d_{i}", name, "mm", "", "dobras_metodo") for i, name in enumerate(FOLDS)],
    "perimetria": [(f"p_{i}_{side}", name, "cm", side, "perimetria_metodo")
                   for i, name in enumerate(("Peitoral", "Cintura", "Quadril", "Bíceps", "Coxa", "Panturrilha"))
                   for side in (("",) if i < 3 else ("esquerdo", "direito"))],
    "teste": [("teste_peso", "Peso no teste", "kg", "", "protocolo"),
              ("mets", "METs informados", "MET", "", "protocolo"),
              ("vo2", "VO₂", "", "", "vo2_metodo")],
    "bio": [(f"bio_{key}", name, unit, "", "bio_metodo") for key, (name, unit) in BIO.items()],
}
TEXT = ("dobras_metodo", "perimetria_metodo", "protocolo", "bio_metodo", "vo2_metodo")
UNITS = {"velocidade_unidade": ("km/h", "m/s"), "vo2_unidade": ("mL/kg/min", "L/min")}
MAX_STEPS = 60
MAX_PDF = 5 * 1024 * 1024
DECIMAL = re.compile(r"[0-9]{1,6}(?:[.,][0-9]{1,6})?")


def parse(form, confirm):
    errors = {}
    data = {}
    measurements = []

    def number(key, raw, maximum=10000, integer=False, minimum=0):
        value = raw.strip()
        if not value:
            return None
        if DECIMAL.fullmatch(value):
            parsed = Decimal(value.replace(",", "."))
            if minimum <= parsed <= maximum and (not integer or parsed == int(parsed)):
                return int(parsed) if integer else format(parsed.normalize(), "f")
        errors[key] = "Informe um número inteiro válido." if integer else "Informe um valor decimal válido."
        return None

    for key in TEXT:
        value = form.get(key, "").strip()
        if len(value) > 150 or "\x00" in value:
            errors[key] = "Use até 150 caracteres válidos."
        data[key] = value
    for key in ("data", "teste_data", "bio_data"):
        value = form.get(key, "")
        try:
            parsed = date.fromisoformat(value) if value else None
            if (key == "data" and not parsed) or (parsed and
                (parsed.isoformat() != value or not date(1900, 1, 1) <= parsed <= today())):
                raise ValueError
            data[key] = parsed.isoformat() if parsed else None
        except ValueError:
            errors[key] = "Informe uma data válida até hoje."
    for key, allowed in UNITS.items():
        value = form.get(key, "")
        if value and value not in allowed:
            errors[key] = "Selecione uma unidade válida."
        data[key] = value
    data["teste_idade"] = number("teste_idade", form.get("teste_idade", ""), 130, True, 1)

    for group, fields in FIELDS.items():
        for key, _, unit, side, method in fields:
            value = number(key, form.get(key, ""), 100 if key == "bio_percentual" else 10000)
            if value is None:
                continue
            source = form.get(f"{key}_origem", "manual") if group == "bio" else "manual"
            if source not in {"manual", "laudo"}:
                errors[key] = "Origem inválida."
            if key == "vo2" and not (data["vo2_unidade"] and data["vo2_metodo"]):
                errors[key] = "Informe também unidade e método do VO₂."
            if confirm and group == "dobras" and not data[method]:
                errors[method] = "Informe o método das dobras."
            measurements.append(dict(indicador=key, valor=value, unidade=unit or data["vo2_unidade"],
                                     lado=side or None, metodo=data[method] or None, fonte=source))
    rows = []
    minutes = set()
    for index in range(MAX_STEPS):
        prefix = f"linha_{index}_"
        raw = {field: form.get(prefix + field, "") for field in ("minuto", "velocidade", "fc")}
        if not any(raw.values()):
            continue
        minute = number(prefix + "minuto", raw["minuto"], 600, True)
        speed = number(prefix + "velocidade", raw["velocidade"], 150)
        heart = number(prefix + "fc", raw["fc"], 300, True, 1)
        if minute is None or minute in minutes:
            errors[prefix + "minuto"] = "Informe um minuto válido e único."
        if speed is None:
            errors[prefix + "velocidade"] = "Informe a velocidade."
        minutes.add(minute)
        rows.append(dict(minuto=minute, velocidade=speed, fc=heart))
    if rows and not data["velocidade_unidade"]:
        errors["velocidade_unidade"] = "Selecione a unidade da velocidade."
    if confirm:
        if not (measurements or rows):
            errors["data"] = "Registre pelo menos uma medição ou linha do teste."
        if rows or data["teste_idade"] or any(m["indicador"] in {"teste_peso", "mets", "vo2"} for m in measurements):
            if not data.get("teste_data"):
                errors["teste_data"] = "Informe a data do teste."
            if not data["protocolo"]:
                errors["protocolo"] = "Informe o protocolo."
    data.update(medicoes=measurements, linhas=sorted(rows, key=lambda row: row["minuto"] or 0))
    return data, errors


def form_values(data):
    values = {**data}
    for item in data.get("medicoes", []):
        values[item["indicador"]] = item["valor"]
        values[item["indicador"] + "_origem"] = item["fonte"]
    for index, row in enumerate(data.get("linhas", [])):
        values.update({f"linha_{index}_{key}": value for key, value in row.items()})
    return values

