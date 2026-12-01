# Thiago Personal · Relatório do primeiro encontro

Em **Relatórios**, busque a ficha pelo nome e abra seu registro. Selecione um aluno cadastrado ou cadastre e vincule um novo aluno. O relato original aparece para consulta privada, separado das sugestões por regras e do registro do profissional.

O editor salva proposta, justificativa, próximos passos e notas privadas. Desmarque **Incluir sugestões das regras no PDF** para descartá-las da revisão. A prévia imprime o conteúdo que está no formulário e exibe a marca de rascunho. Vincule o aluno, escreva a proposta e confirme a aprovação para guardar o PDF. Uma edição posterior volta para **Em revisão**. As versões aprovadas continuam disponíveis no fim da ficha.

Os PDFs aprovados ficam em `thiago_personal.relatorio_versoes` (BYTEA, limite de 5 MiB por PDF), com autor, data, revisão, ficha e snapshot. O papel de execução pode inserir e ler versões, com download restrito a sessões ativas. A aprovação é transacional e a chave ficha/revisão reaproveita o mesmo documento. O catálogo, aviso e respostas originais permanecem intactos. Os templates reutilizáveis de impressão ficam em `app/templates/print/`.

## Windows

Na raiz do projeto, com o Chrome instalado:

```bat
.venv-web\Scripts\python.exe -m pip install -r requirements-web.txt
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade tp_0002_anamneses:head --sql
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
iniciar_thiago_8006.bat
```

Execute a migração online depois de configurar a conexão de operador e confirmar o destino de teste conforme [a fundação](FUNDACAO_THIAGO.md). Na sessão Windows, encerre a API antiga antes do BAT se ela já estiver rodando. O gerador detecta o Chrome nos diretórios usuais. Se necessário, defina o executável via `THIAGO_PDF_CHROME` no `.env.thiago` privado ou instale o Chromium gerenciado com `.venv-web\Scripts\python.exe -m playwright install chromium`.

Abra [o formulário](http://127.0.0.1:8006/) com dados fictícios. Envie, entre em [Relatórios](http://127.0.0.1:8006/relatorios), edite, baixe a prévia e aprove. Repita a aprovação sem mudar a revisão. Altere a proposta, aprove uma nova revisão e baixe ambas. Saia e confira se as URLs de download voltam ao login.

## Validação e pendências

- `python -m unittest discover -s tests -p "*_web.py" -v` exercita as rotas, recuperação de edição, reaprovação e contrato com repositório e Auth substituídos nos testes.
- A prévia e o PDF final foram gerados de verdade pelo Chrome em A4 e inspecionados com texto longo, acentos, rodapé, zero e ausência de resposta.
- Em PostgreSQL 17 standalone, uma base descartável confirmou os privilégios, as duas revisões, o reenvio sem sobrescrita e a preservação das sentinelas do legado e do Iago. O PDF real de cinco páginas foi escrito e lido pelo papel restrito com o mesmo SHA-256. O acesso TCP a essa instância foi recusado com erro 10013. A auditoria dos papéis reais, a transação pelo driver via TCP e o percurso ponta a ponta com Supabase Auth precisam ser repetidos no ambiente de teste confirmado.
- Neste checkout, `.env.thiago` e `THIAGO_DATABASE_URL` estão ausentes. O POST público foi reproduzido pelo ASGI com dados fictícios e retornou 503, como esperado para a configuração ausente. Isso descreve o ambiente atual. O Supabase de teste segue sem confirmação local, portanto não foi aplicado SQL remoto.

A configuração da fase 6 e o contrato estão no [plano de migração](PLANEJAMENTO_MIGRACAO_THIAGO_PERSONAL.md#fase-6---piloto-com-chatgpt-via-api). A fase 3 usa regras Python e revisão manual.

## Arquivos alterados

| Área | Arquivos |
|---|---|
| Fluxo e persistência | `app/main.py`, `app/db.py`, `app/report_db.py`, `app/isolation.py`, `migrations_thiago/versions/0003_relatorios.py` |
| Tela profissional | `app/templates/private.html`, `report_case.html`, `report_editor.html`, `report_retry.html`, `app/static/site.css` |
| Contrato e PDF | `app/report_analysis.py`, `app/report_pdf.py`, `app/templates/print/{base.html,first_meeting.html,footer.html,report.css}` |
| Testes | `tests/test_relatorios_web.py`, `tests/test_anamnese_postgres.py` |
| Configuração e guia | `requirements-web.txt`, `thiago.env.example`, `README.md`, `docs/PLANEJAMENTO_MIGRACAO_THIAGO_PERSONAL.md`, `docs/RELATORIO_FASE_3.md` |

