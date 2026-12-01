# Thiago Personal · Anamnese pública

A página inicial oferece preenchimento sem conta nem convite, navegação entre cinco etapas, revisão editável e aviso de homologação. O navegador conserva o rascunho apenas na página aberta. O servidor valida de novo antes de gravar. Use somente dados fictícios.

O cabeçalho da web usa `anamnese/assets/logo_thiago_escuro.png` nas páginas públicas e internas. A imagem encontrada com transparência estava em `logo_thiago.png` e foi copiada para o nome novo. O Streamlit usa o PNG original, encontrado como `logo_thiago_antiga.png`.

## Roteiro de validação no Windows

Na raiz `C:\dev_yc\versionador_ambientes\ambiente_homologacao\sistema_thiago`, instale as dependências atualizadas no ambiente web. Encerre a janela da API anterior com Ctrl+C antes do BAT, pois o iniciador reaproveita processos que já atendem na porta 8006.

```bat
.venv-web\Scripts\python.exe -m pip install -r requirements-web.txt
iniciar_thiago_8006.bat
```

Abra [a anamnese](http://127.0.0.1:8006/) e [o login](http://127.0.0.1:8006/login) em desktop e em largura móvel. Para comparação, use outro CMD para iniciar o Streamlit.

```bat
.venv\Scripts\python.exe -m streamlit run anamnese/app.py --server.port 8502
```

1. Informe um nome fictício. Tente avançar sem contato, depois preencha e-mail ou telefone.
2. Em Saúde, abra os exames opcionais. Informe um exame fictício e altere uma resposta que ativa um campo para conferir o descarte do detalhe.
3. Informe dor com intensidade zero, água com vírgula decimal e objetivo **Outro**. Tente revisar sem a descrição do objetivo.
4. Corrija uma resposta na revisão. Leia o aviso e envie. Confira o recebimento em `/relatorios` com profissional autorizado. Após sair, abra de novo a URL privada e confira o redirecionamento.
5. Com banco indisponível, confira que o envio retorna erro e as respostas ficam na página. Depois que o banco voltar, use o mesmo botão para repetir.

## Banco e configuração

A revisão `tp_0002_anamneses` sucede a fundação. A fila mostra até 50 recebimentos recentes com nome, data em America/Sao_Paulo e status. O papel restrito pode inserir a ficha e consultar apenas as colunas necessárias para a fila e a idempotência. A gravação usa JSONB, status inicial `recebida`, UUID, carimbo do PostgreSQL, catálogo `0.2` e aviso `homologacao-web-v1`. A referência ao aluno pode ficar vazia.

A chave de envio é única. O mesmo envio normalizado retorna a mesma confirmação. Uma alteração para a mesma chave resulta em conflito. A confirmação é devolvida depois de o PostgreSQL confirmar a transação.

Siga [a fundação](FUNDACAO_THIAGO.md) para confirmar o projeto Supabase **de teste** do Iago, configurar as credenciais separadas, conferir os papéis reais e manter `thiago_personal` fora da Data API. Para rever apenas a alteração desde a fundação e testar o Alembic online em banco descartável, use:

```bat
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade tp_0001_fundacao:head --sql
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
```

Para o teste concorrente, configure `THIAGO_INTAKE_TEST_URL` com a conexão do operador de um PostgreSQL **local** descartável cujo nome termine em `_test`. Aponte `THIAGO_DATABASE_URL` para o mesmo banco com o papel `thiago_personal_app`. O teste usa um UUID próprio, compara o resultado de duas gravações simultâneas e remove sua ficha fictícia ao terminar.

```bat
.venv-web\Scripts\python.exe -m unittest discover -s tests -p "*_web.py" -v
.venv-web\Scripts\python.exe -m unittest discover -s tests -p test_anamnese_postgres.py -v
.venv\Scripts\python.exe -m unittest discover -s tests -p test_etapa_a.py -v
node --check app/static/intake.js
```

## Evidências e pendências

- Passaram 15 testes ASGI de anamnese e da fundação e quatro testes do Streamlit. Os testes ASGI substituíram Auth e as chamadas externas ao banco.
- No Chrome, as páginas inicial e de login e o formulário completo foram testados em 1440, 390 e 320 px, com as rotas atendidas em memória. O fluxo cobriu foco em campos inválidos, condicionais, exame opcional, zero, data, decimal, revisão, falha de banco e nova tentativa com a mesma chave e conteúdo.
- Em PostgreSQL 17 descartável, no modo standalone, foram aplicados o SQL da revisão a partir da fundação e o SQL gerado para a revisão já atualizada. O SQL de envio e fila foi exercitado sob o papel restrito, com reenvio, chave repetida, versões, grants e preservação dos objetos sentinela do Iago e do histórico legado.
- O checkout continua sem configuração privada do Thiago nem referência confirmada para o Supabase de teste. O SQL remoto ficou pendente. É preciso repetir a migração online, a auditoria com os papéis reais, a concorrência em conexões reais e o aceite com Supabase Auth e navegador na porta 8006. Valide o aviso, o contato e a retenção antes de usar dados reais.

