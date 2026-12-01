# Thiago Personal · Fundação web em homologação

## Inventário

A raiz operacional é `C:\dev_yc\versionador_ambientes\ambiente_homologacao\sistema_thiago`. Ela contém o código atual, o plano geral em `docs/PLANEJAMENTO_MIGRACAO_THIAGO_PERSONAL.md`, o ambiente Streamlit e os PNGs originais em `anamnese/assets/`. A pasta irmã `streamlit_thiago` está ausente neste Windows. A raiz encontrada é uma cópia sem metadados Git, portanto não há status ou histórico Git verificável. O código e o ambiente instalados do Streamlit foram preservados.

| Área | Fonte atual |
|---|---|
| Streamlit e identidade | `anamnese/app.py`, `anamnese/views/`, `anamnese/branding.py` e `anamnese/assets/` |
| Questionário v0.2 | `anamnese/domain/questionario.py` define cinco seções, IDs, ordem, opções e condicionais. `anamnese/domain/schemas.py` valida os dados. A prévia web usa a ordem do mesmo catálogo. |
| Painel e acesso legado | `anamnese/services/auth.py` autoriza por OIDC. `painel.py` mantém cadastros, consulta e autoria dos pareceres. |
| Convite e envio legado | `convites.py` verifica o token. `submissao.py` vincula a ficha ao aluno e consome o convite na mesma transação. |
| PostgreSQL legado | `anamnese/settings.py`, `db/session.py`, `db/models.py` e `migrations/`. A revisão `0001_etapa_b` mantém seu próprio histórico. |

As contagens de `public.alunos`, `public.anamneses`, `public.pareceres_equipe` e `public.convites` ficaram pendentes. A conexão a 55432 e o acesso ao Docker Desktop foram bloqueados neste ambiente. O README identifica a base anterior como homologação com dados fictícios. A fundação começa sem carga. Havendo registros válidos a preservar, planeje carga idempotente separada, com conferência de contagens e amostras, preservando UUIDs, datas, versões e vínculos e mapeando o autor OIDC para a nova identidade.

## Executar no Windows

No CMD, instale as dependências da web em um ambiente dedicado. O arquivo privado é opcional para a prévia pública e obrigatório para o login real.

```bat
cd /d C:\dev_yc\versionador_ambientes\ambiente_homologacao\sistema_thiago
python -m venv .venv-web
.venv-web\Scripts\python.exe -m pip install -r requirements-web.txt
iniciar_thiago_8006.bat
```

O BAT usa [127.0.0.1:8006](http://127.0.0.1:8006). Ele reaproveita um servidor Thiago em funcionamento, inicia a API em janela separada quando necessário e abre uma nova janela do Chrome com um perfil temporário vazio a cada execução. Os perfis ficam em `%TEMP%\Thiago_Chrome_8006_*`. Cada janela aberta usa seu próprio perfil. Use `Ctrl+C` na janela da API para reiniciar o backend depois de alterar a configuração.

Execução manual e testes:

```bat
.venv-web\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8006 --no-access-log
.venv-web\Scripts\python.exe -m unittest discover -s tests -p test_fundacao_web.py -v
```

Em outro CMD, o legado pode ser iniciado em paralelo, na raiz do projeto, pela [porta 8502](http://127.0.0.1:8502/?modo=demo). O painel legado depende da respectiva configuração de banco e OIDC descrita no README.

```bat
.venv\Scripts\python.exe -m streamlit run anamnese/app.py --server.port 8502
```

## Confirmar o Supabase de teste

1. Confira no Dashboard e na configuração operacional do Iago a referência exata do projeto de **teste**, a identidade SQL usada pelo Iago, os schemas expostos pela Data API e as aplicações que dependem do projeto. O metadado local de vínculo do Iago identifica o nome `iago-system` e não comprova o ambiente. Mantenha `thiago_personal` fora dos schemas expostos. Confira espaço, tráfego, backups e política do plano antes de usar dados reais.
2. Use duas conexões distintas ao mesmo banco de teste. O operador de migração precisa poder criar o schema e deve manter sua propriedade. Provisione `thiago_personal_app` como papel `LOGIN` com senha exclusiva, `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`, sem grupos, propriedade ou grants adicionais. Use o mecanismo administrativo seguro de gestão de senha. O papel lê a lista de profissionais e pode ler, inserir e excluir sessões. Caso um papel administrativo seja usado pelo Iago, a validação de isolamento deve bloquear a entrega.
3. Copie `thiago.env.example` para `.env.thiago` uma única vez. Use `THIAGO_SUPABASE_TEST_REF` confirmado e a chave pública do Auth desse projeto em `THIAGO_SUPABASE_PUBLISHABLE_KEY`. Defina `THIAGO_DATABASE_URL` com o papel restrito. Defina `THIAGO_MIGRATION_URL` e `THIAGO_IAGO_DB_ROLES` somente no ambiente do operador. Use `postgresql+psycopg`, conexão direta ou pooler de sessão na porta 5432, e `sslmode=verify-full` com a CA correta em `sslrootcert`. No pooler use o usuário com o sufixo do projeto. Mantenha as credenciais no servidor.
4. Execute a auditoria de leitura e revise o SQL gerado. Após registrar o destino testado, defina `THIAGO_CONFIRMED_MIGRATION_REF` com a mesma referência confirmada e execute o upgrade. A auditoria pré e pós-estrutura verifica privilégios efetivos e inclui permissões herdadas de PUBLIC. Se detectar acesso cruzado, o upgrade é revertido integralmente. Grants concedidos aos aplicativos existentes devem ser tratados com os respectivos responsáveis.

```bat
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head --sql
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini upgrade head
.venv-web\Scripts\python.exe -m alembic -c alembic-thiago.ini -x audit=1 upgrade head
```

O histórico fica em `thiago_personal.alembic_version`. Para o ensaio, use primeiro um PostgreSQL descartável com o mesmo papel de execução, uma tabela sentinela de outro schema e papéis simulando Iago e a API. Confira que a segunda execução mantém a revisão e que o papel Thiago não pode ler a sentinela. No projeto real, repita com os papéis efetivos e faça um teste funcional no Iago. O SQL offline é para revisão. A aplicação é pelo comando online, que verifica o destino e os grants antes de concluir a transação.

## Provisionar a área profissional

- Cadastre a conta de teste no Supabase Auth por operação administrativa. Insira o UUID confirmado pelo Auth e o e-mail correspondente, normalizado para minúsculas, em `thiago_personal.profissionais` com a credencial de operador. O UUID ativo é conferido no login e a cada acesso privado. Se o e-mail mudar no Auth, sincronize o valor usado na recuperação. Desativar o profissional bloqueia suas sessões.
- Defina `THIAGO_ORIGIN` como a origem exata do site. Localmente, use `http://127.0.0.1:8006`. Se for hospedado, use HTTPS, origem dedicada e um processo Uvicorn para a limitação de tentativas em memória. Atrás de proxy, configure o endereço confiável do proxy para identificação do IP e suprima logs de URLs do retorno com `code`. Sessões opacas têm duração máxima de uma hora, com hash persistido e revogação no logout. A limitação por processo reinicia junto com o servidor.
- Na lista de redirecionamentos do projeto, adicione a URL exata `THIAGO_ORIGIN/login/retorno`, mantendo as configurações globais e os demais endereços. O fluxo PKCE exige abrir o e-mail no mesmo navegador e perfil onde foi solicitado. O retorno permite apenas trocar a senha do UUID autorizado. Defina `THIAGO_RECOVERY_KEY` com uma chave Fernet gerada no ambiente privado do operador. O token da recuperação fica cifrado no cookie por até cinco minutos. Valide a política de senha e o template de recuperação já configurados no Iago com uma conta fictícia.
- A raiz entrega a prévia sem gravação. As páginas privadas são a base para as próximas fases. Arquivos privados serão configurados quando houver um fluxo de laudos ou PDFs.

Referências do Supabase: [recuperação e troca do código em PKCE](https://supabase.com/docs/guides/auth/sessions/pkce-flow) e [exposição de schemas na Data API](https://supabase.com/docs/guides/api/using-custom-schemas).

## Validação da entrega

- Nove testes da fundação passaram pelo ASGI com Auth e acesso ao banco simulados. Cobrem fluxo público, acesso privado, UUID não autorizado, logout, expiração, CSRF, cookies HTTPS, limitação de tentativas, redirecionamento da recuperação e vínculo da conexão TLS ao projeto.
- A prévia foi aberta no Chrome em 1440, 390 e 320 px. Logo, enquadramento, etapas, avanço e link profissional foram conferidos. Quatro testes do Streamlit, incluindo o fluxo do formulário da Etapa A, passaram.
- O SQL Alembic foi revisado e executado em PostgreSQL 17 descartável no modo standalone. Foram verificados a estrutura, os grants nos dois sentidos, o uso das sessões pelo papel restrito e a preservação do histórico legado e da tabela sentinela simulada. Também foi aplicado o SQL gerado para um banco já na revisão atual.

Ainda falta confirmar e acessar o Supabase de teste, executar o Alembic online duas vezes pela conexão do operador, confirmar isolamento com os papéis reais, testar login e recuperação com Auth real e obter as contagens do legado. O ambiente isolado bloqueou loopback. A abertura pelo BAT e o funcionamento simultâneo nas portas 8006 e 8502 precisam ser confirmados na sessão normal do Windows.
