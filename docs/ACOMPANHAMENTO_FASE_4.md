# Acompanhamento e bioimpedância

Em /acompanhamento, selecione um aluno cadastrado em Relatórios e abra o histórico ou uma nova avaliação. Salve o rascunho antes de sair. A confirmação fecha a avaliação. As revisões anteriores ficam disponíveis para consulta com autoria e data.

O laudo é opcional. Anexe um PDF de até 5 MiB e use **Salvar rascunho e extrair sugestões**. A página mostra a primeira página rasterizada, os campos editáveis e o download autenticado do documento integral. Confira e corrija os valores antes de confirmar. PDFs com texto são lidos nas primeiras dez páginas, procurando linhas com rótulo, valor e unidade inequívocos. O lançamento manual fica disponível mesmo sem extração.

Para extração e prévia, instale Poppler com `pdftotext` e `pdftoppm` no PATH ou configure `THIAGO_POPPLER_DIR` no `.env.thiago`. Para OCR opcional da primeira página digitalizada, instale Tesseract com o idioma português (`por`), coloque-o no PATH e defina `THIAGO_PDF_OCR=true`. OCR produz sugestões que exigem conferência.

## Execução no Windows

Após confirmar as conexões de operador e de execução e o destino de **teste**, conforme [Fundação](FUNDACAO_THIAGO.md):

```bat
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade tp_0003_relatorios:head --sql
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
iniciar_thiago_8006.bat
```

O SQL de revisão e o teste isolado não alteram o Supabase. Para validar o navegador com banco real, use dois alunos fictícios, salve e reabra duas datas, confira a revisão e o laudo, confirme e saia. Reteste também o PDF do primeiro encontro conforme [Fase 3](RELATORIO_FASE_3.md).

## Persistência

A revisão `tp_0004_avaliacoes` acrescenta `thiago_personal.avaliacao_versoes`. Cada versão vincula aluno, data, estado e autor. O papel da aplicação pode ler e inserir, sem atualizar ou remover versões. O PDF fica em BYTEA na própria transação. Os valores decimais ficam em texto decimal canônico no JSONB para reconstrução exata com Decimal, e cada medição guarda indicador, valor, unidade, lado, método e fonte. A FC ausente fica nula, e pesos de teste e bioimpedância têm indicadores distintos. Confirmação e salvamento usam o UUID da avaliação, a revisão e bloqueio transacional para tratar reenvio e conflito.

## Arquivos

- Rota e persistência — `app/main.py`, `app/assessment.py`, `app/assessment_db.py`, `app/isolation.py`, `migrations_thiago/versions/0004_avaliacoes.py`
- Interface — `app/templates/assessments.html`, `app/templates/assessment.html`, `app/static/assessment.js`, `app/static/site.css`
- Laudo e configuração — `app/assessment_pdf.py`, `thiago.env.example`
- Testes — `tests/test_acompanhamento_web.py`, `tests/test_fundacao_web.py`

```bat
.venv-web\Scripts\python.exe -m unittest discover -s tests -p "*_web.py" -v
.venv\Scripts\python.exe -m unittest discover -s tests -p test_etapa_a.py -v
node --check app/static/assessment.js
```

Nesta sessão, a validação SQL foi feita em PostgreSQL 17 descartável no modo standalone. O app não encontrou `.env.thiago`, chave OpenAI carregada, referência de teste confirmada, conexões de execução e operador, papéis SQL do Iago ou configuração de Auth. O POST de anamnese continua retornando 503 sem conexão configurada. A fase mantém IA desligada e requer validação ponta a ponta com Auth e Supabase antes de homologação remota.

