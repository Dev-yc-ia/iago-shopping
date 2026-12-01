# TB Anamnese — Etapa B

A fundação FastAPI roda em paralelo na porta 8006. Consulte [Fundação web do Thiago](docs/FUNDACAO_THIAGO.md) para executar com o BAT, configurar a área profissional e revisar as migrações.

A [anamnese pública da fase 2](docs/ANAMNESE_FASE_2.md) tem preenchimento, revisão, envio e fila privada de recebimentos.

O [relatório do primeiro encontro](docs/RELATORIO_FASE_3.md) acrescenta vínculo de aluno, revisão profissional e PDF aprovado com versões privadas.

Aplicação Streamlit em homologação, exclusivamente com dados fictícios. Reaproveita o formulário aceito na Etapa A: cinco categorias, catálogo v0.2, condicionais, escalas, revisão e confirmação. A demonstração continua temporária. O convite grava uma ficha no PostgreSQL. O painel usa login OIDC e autorização consultada no servidor em cada operação interna.

## Executar no CMD

Na entrega, o PostgreSQL e o Streamlit já foram iniciados. Abra http://localhost:8502. O painel fica em http://localhost:8502/?pagina=painel e a demonstração em http://localhost:8502/?modo=demo.

Para iniciar novamente, após encerrar a instância anterior:

```bat
cd /d C:\dev_yc\versionador_ambientes\ambiente_homologacao\sistema_thiago
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
docker compose up -d postgres
python -m alembic upgrade head
python -m streamlit run anamnese/app.py
```

A porta 8502 foi escolhida porque já havia instâncias na 8501. `.streamlit/config.toml` restringe o servidor a 127.0.0.1; isto não publica o formulário na rede. Para testar em aparelho físico será necessário configurar um endereço acessível e a URL de retorno do OIDC correspondente. Em uma futura hospedagem, definir HTTPS, endereço de escuta e `PUBLIC_BASE_URL` coerentes.

O ambiente `.venv` foi criado na Etapa A e ampliado nesta etapa. Em outra máquina, use `python -m venv .venv` antes de ativá-lo. O `requirements.txt` fixa Streamlit 1.57.0 e Starlette 1.3.1: a combinação com Starlette 1.10.0 (e a tentativa com 1.9.0) falhou no carregamento HTTP do logo; 1.3.1 foi conferida no navegador e na entrega de mídia.

## Configuração do PostgreSQL

Foi preparado um `.env` privado **na raiz deste projeto**, com senha aleatória local e as variáveis da `.env.example`. Ele é ignorado pelo versionamento. Não sobrescreva esse arquivo depois que o volume tiver sido criado: trocar a variável não troca a senha de um volume PostgreSQL existente.

Em instalação nova, copie `.env.example` para `.env`, escolha uma senha local e substitua a mesma senha nas URLs antes de executar o Compose. Caracteres reservados na URL devem ser codificados; uma senha aleatória com caracteres de URL evita esse ajuste. Não use o exemplo como credencial publicada.

O Compose cria o projeto `tb-anamnese-homologacao`, com PostgreSQL 17 e volume próprio. Publica somente `127.0.0.1:55432`. Os outros contêineres existentes foram preservados.

- `DATABASE_URL`: conexão `postgresql+psycopg://.../tb_anamnese`.
- `PUBLIC_BASE_URL`: `http://localhost:8502`, usado para gerar os links. Não é derivado do navegador.
- `INVITE_TTL_HOURS`: 72, configurável entre 1 e 720 horas.
- `TEST_DATABASE_URL`: banco separado, local, terminado em `_test`.

A aplicação carrega somente `.env` da raiz, sem busca em diretórios ancestrais ou em `antigos/`. Variáveis já definidas no processo têm prioridade. OIDC usa exclusivamente os segredos privados do Streamlit, sem credenciais no `.env`.

## Migração efetiva

```bat
python -m alembic upgrade head
python -m alembic current
python -m alembic check
```

A revisão `0001_etapa_b` cria `usuarios`, `alunos`, `convites`, `anamneses`, `pareceres_equipe` e índices/constraints; Alembic mantém sua tabela de versão. Não há criação automática de tabelas pelo app. A migração foi aplicada em PostgreSQL vazio e `alembic check` não encontrou divergências com os modelos. `downgrade` remove tabelas e dados: não é necessário para operar nem para repetir testes.

## Configurar OIDC e provisionar o primeiro usuário

1. Cadastre uma aplicação OIDC no provedor escolhido. Configure a URL de retorno exata `http://localhost:8502/oauth2callback`. Use o mesmo hostname ao abrir o painel.
2. Copie `.streamlit/secrets.example.toml` para `.streamlit/secrets.toml` e preencha os campos privados `[auth]`: `redirect_uri`, `cookie_secret` aleatório, `client_id`, `client_secret`, `server_metadata_url`. Em `[tb]`, informe `oidc_issuer` com o valor exato do emissor (`iss`). O exemplo não habilita acesso.
3. Obtenha o identificador estável `sub` da conta no provedor. Não use o e-mail como substituto. Autorize explicitamente essa identidade pelo comando local de operador:

```bat
python -m anamnese.manage autorizar-usuario --issuer "https://EMISSOR_EXATO" --subject "SUB_EXATO_DA_CONTA"
```

4. Reinicie o Streamlit, abra `http://localhost:8502/?pagina=painel` e clique em **Entrar com OIDC**. Somente o par `iss` + `sub`, ativo e com papel profissional/admin no banco, é aceito. A expiração do token também é conferida. Uma conta desconhecida continua sem acesso, mesmo autenticada.

Para revogar a autorização:

```bat
python -m anamnese.manage desativar-usuario --issuer "https://EMISSOR_EXATO" --subject "SUB_EXATO_DA_CONTA"
```

O comando exige acesso local de operador ao banco e não autentica ninguém. Não existe conta fixa, senha interna, parâmetro de URL, identidade fictícia ou opção de desenvolvimento que abra o painel no app. As identidades simuladas estão restritas aos testes e ao banco de testes. Sem configuração OIDC, o painel mostra a pendência e não consulta/exibe cadastros ou fichas. Não é necessário configurar OIDC para usar a demonstração.

A integração segue a [autenticação oficial do Streamlit](https://docs.streamlit.io/develop/concepts/connections/authentication), com os parâmetros de [st.login](https://docs.streamlit.io/develop/api-reference/user/st.login) e claims de [st.user](https://docs.streamlit.io/develop/api-reference/user/st.user). OIDC autentica; a autorização dos registros é responsabilidade da aplicação.

## Operação e garantias

No painel, cadastre um aluno fictício com ao menos um contato, selecione-o explicitamente e gere o convite. Copie o link exibido na criação. O token original não é recuperável pela listagem: o banco guarda apenas SHA-256 de um token criptográfico de 256 bits. A tela lista convites pendentes, usados, expirados e revogados, e permite revogar pendentes. Não habilite logs de URLs completas em um futuro proxy sem ocultar o parâmetro `convite`; não copie links para relatórios de teste.

O aluno abre o link, responde ao mesmo formulário e confirma. A validade é checada na entrada e novamente após o bloqueio do convite no PostgreSQL. O serviço revalida respostas e aviso, obtém o aluno pelo convite no servidor, insere ficha e consome convite na mesma transação. Confirma somente depois do commit. Falhas mantêm as respostas em sessão para nova tentativa. Um envio repetido retorna confirmação genérica; não revela a ficha nem seus pareceres.

A unicidade de `anamneses.convite_id` impede duas fichas por convite; a chave estrangeira composta mantém o vínculo convite/aluno. Os UUIDs dos alunos são estáveis. As respostas ficam em JSONB por categoria, com IDs de perguntas e versões do catálogo/aviso. Datas são serializadas em ISO; timestamps do banco usam fuso. Alterar o cadastro não muda a ficha original.

O painel busca fichas pelo nome registrado na própria resposta, abre as cinco categorias e registra pareceres de endocrinologia, nutrição esportiva, fisioterapia esportiva e observações integradas. Cada registro guarda data, autor e timestamps. A etapa não edita respostas enviadas ou pareceres anteriores. O público nunca recebe dados desses registros por um convite usado.

Os rascunhos são separados por modo e hash do convite na sessão, inclusive ao trocar entre dois convites ou voltar à demonstração. Antes do envio, continuam temporários e podem ser perdidos ao fechar/recarregar a sessão.

## Marca e formulário aceito

Cabeçalho compartilhado em `anamnese/branding.py`, com o mesmo CSS, proporção e largura de logo da Etapa A. O arquivo oficial é `anamnese/assets/logo_thiago.png`. Substitua esse PNG autorizado para trocar a marca; na ausência, aparece **THIAGO BUSTAMANTE · PERSONAL**. O arquivo disponível foi preservado e usado no formulário e no painel. Ambos os ramos, com e sem arquivo, foram verificados por AppTest; o logo real também foi observado no navegador.

O catálogo permanece em `anamnese/domain/questionario.py`. Exames continuam opcionais, com a configuração aceita `SHOW_EXAMS` em `anamnese/views/formulario.py`. O tema e as perguntas foram preservados. Foram mantidos os limites numéricos propostos na Etapa A e a descrição obrigatória para o objetivo Outro. A validação recebeu apenas proteção adicional contra tipos inválidos enviados ao serviço.

## Testes executáveis

O banco de testes já foi criado nesta entrega. Para uma instalação nova, crie-o uma única vez:

```bat
docker compose exec -T postgres createdb -U tb_anamnese tb_anamnese_test
```

Depois:

```bat
python -m compileall -q anamnese migrations tests
python -m pip check
python -m unittest discover -s tests -v
```

Os testes de B usam PostgreSQL real, migram o banco `_test` e limpam somente suas tabelas entre cenários. Recusam banco não local, sem sufixo `_test` ou igual ao banco principal. Se não houver `TEST_DATABASE_URL`, os cenários de PostgreSQL são marcados como não executados; SQLite não os substitui. AppTest usa simulação de identidade exclusivamente no código de testes, sem alterar o OIDC do app.

## Roteiro de aceite no navegador

Após configurar o provedor e autorizar a conta:

1. Abra o painel sem login e confira que não há dados. Teste também uma conta desconhecida e uma desativada; ambas devem ser negadas.
2. Entre como profissional autorizado. Cadastre “Aluno Exemplo” com `aluno@example.com`, selecione-o e gere o link. Confira que ele aparece somente nessa criação; a listagem deve mostrar o estado pendente. Crie um segundo aluno e convite.
3. Em janela separada, abra o primeiro convite. Preencha as cinco etapas, volte e confira as respostas. Teste dor Sim com nota zero, mude para Não e confira a limpeza dos detalhes. Revise e envie. A confirmação deve aparecer sem permitir abrir a ficha pelo link público.
4. No painel, localize e abra a ficha. Confira aluno, respostas originais e versões. Registre um parecer fictício com data e texto. Reabra a ficha e confirme a permanência do registro.
5. Reinicie o Streamlit e repita a consulta. Abra novamente o convite usado: deve aparecer apenas a confirmação genérica, sem duplicar ficha. Use o segundo convite e confira que o rascunho do primeiro aluno não aparece.
6. Revogue um convite pendente e teste seu link. Para expiração e concorrência, execute também a suíte automatizada, que controla os prazos e duas confirmações simultâneas.
7. Confira demonstração temporária, marca e formulário em tela estreita e desktop. Não forneça dados reais na homologação.

**Pendente nesta entrega:** login real no provedor e o percurso autenticado de ponta a ponta no navegador, pois não foram fornecidas credenciais OIDC nem o `iss`/`sub` da conta a autorizar. O fluxo público até o PostgreSQL e a permanência da confirmação após reinício foram observados no navegador com banco de testes separado. Cadastro, listagem, autorização e pareceres foram verificados por serviços e AppTest.

A Etapa B termina com ficha e pareceres persistidos. Não há fila, IA, PDF ou e-mail. A Etapa C depende da próxima validação.
