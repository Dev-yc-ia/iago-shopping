"""Validação do catálogo compartilhada pelo formulário e pela submissão."""
import re
from datetime import date
from .questionario import QUESTIONS, visible

def clean(answers, show_exams=True):
    return {q.id: answers[q.id] for q in QUESTIONS if visible(q, answers, show_exams) and q.id in answers and answers[q.id] is not None and answers[q.id] != ''}

def validate(answers, section=None, show_exams=True):
    errors = {}
    for q in QUESTIONS:
        if section is not None and q.section != section or not visible(q, answers, show_exams): continue
        v = answers.get(q.id)
        blank = v is None or isinstance(v, str) and not v.strip()
        if blank:
            if q.required: errors[q.id] = 'Preencha este campo.'
            continue
        if q.kind in ('number','integer','scale'):
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not q.minimum <= v <= q.maximum or q.kind in ('integer','scale') and int(v) != v:
                errors[q.id] = f'Informe um valor entre {q.minimum} e {q.maximum}.'
        elif q.kind == 'select' and v not in q.options: errors[q.id] = 'Selecione uma opção válida.'
        elif q.kind == 'date' and (not isinstance(v,date) or v > date.today()): errors[q.id] = 'Informe uma data válida, sem estar no futuro.'
        elif q.kind in ('text','textarea') and not isinstance(v,str): errors[q.id] = 'Informe um texto.'
    if section in (None,0):
        email_raw = answers.get('paciente.email', '')
        phone_raw = answers.get('paciente.telefone', '')
        email = email_raw.strip() if isinstance(email_raw,str) else ''
        phone = phone_raw.strip() if isinstance(phone_raw,str) else ''
        if not email and not phone: errors['paciente.email'] = 'Informe pelo menos um contato: e-mail ou telefone.'
        if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): errors['paciente.email'] = 'Informe um e-mail válido.'
        for key in ('paciente.telefone','paciente.telefone_emergencia'):
            raw=answers.get(key,'')
            value=raw.strip() if isinstance(raw,str) else ''
            if value and (not re.fullmatch(r'[+\d\s().-]+',value) or not 10 <= len(re.sub(r'\D','',value)) <= 15): errors[key]='Informe um telefone com DDD, entre 10 e 15 dígitos.'
    return errors

def warnings(answers):
    conditions = [q for q in QUESTIONS if q.section==1 and 4 <= int(q.source.split(':')[1]) <=16 and q.kind=='select']
    if answers.get('saude.condicao')=='Não' and any(answers.get(q.id) in ('Sim','Atual','Anterior','Atual e anterior') for q in conditions):
        return ['Você respondeu “Não” à condição geral e informou um diagnóstico específico. Confira as duas respostas; ambas serão mantidas.']
    return []
