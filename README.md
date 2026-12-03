# MDS SKATEBOARD

Loja em HTML/CSS/JavaScript modular, com Supabase e serviços locais FastAPI.

## Identidade MDS-01

A interface comercial, de conta e administrativa usa MDS SKATEBOARD. O tema claro combina Black, Off White, Concrete e Asphalt, com Impact Red nas ações principais e texto Black. Inter atende controles e conteúdo; Barlow Condensed atende títulos. As fontes oficiais e suas licenças OFL estão em `frontend/assets/fonts`, com carregamento local e `font-display: swap`.

A logo fornecida permanece em `frontend/assets/logos/Logo_IAGO_completa_branca.png`, sem edição da imagem. Seu nome legado garante compatibilidade. As versões `_antiga` ficam preservadas. O rodapé identifica a tecnologia como `powered by IAGO`.

A imagem institucional antiga da tela de acesso permanece no acervo, sem uso na interface. Favicon e imagem social MDS dedicados ainda precisam ser fornecidos; os metadados deixaram de apontar para `logo_link.png`, removido anteriormente.

Rotas, banco, autenticação, estoque, pagamento, domínio e chaves persistentes mantêm os contratos existentes. Os termos dos vendedores, sua versão, hash e texto de aceite continuam intactos e dependem de revisão do titular para eventual mudança jurídica.

## Como Rodar

No Windows, use os atalhos na raiz do projeto:

1. `instalar.bat`
2. `iniciar.bat`

O `iniciar.bat` usa sempre `127.0.0.1:8010`, encerra apenas processos que estejam escutando essa porta, sobe o backend, aguarda `/health` responder e abre a MDS SKATEBOARD automaticamente no Chrome quando ele estiver instalado. Para evitar cache visual entre execuções, o Chrome é aberto com um perfil temporário isolado em `%TEMP%\IAGO_Shopping_Chrome_Profile_8010`, removido e recriado somente para o Shopping. Se uma janela antiga do Chrome ainda estiver usando esse perfil, o script não encerra o navegador: ele cria um perfil limpo com o mesmo prefixo para a execução atual. Se o Chrome não for encontrado nos locais padrão, o script abre `http://127.0.0.1:8010` no navegador padrão.

O script não altera a porta `8000` e não interfere no Hub Operacional IAGO.

Para verificar:

```bat
testar.bat
```

Com o backend local iniciado, a página inicial fica em `/` e o catálogo público fica em `/catalogo/`. Para publicação no GitHub Pages, o conteúdo de `frontend/` deve ser publicado como raiz do site.

## Estrutura

```text
backend/
  config/      Configurações locais não sensíveis
  routers/     Rotas FastAPI
  schemas/     Contratos de resposta
  services/    Ponto futuro para regras de negócio
frontend/
  assets/      Logos e imagens
  config/      Dados mock e configuração visual
  core/        Inicialização da aplicação
  features/    Catálogo, produto, login e admin
  ui/          Componentes de interface
  utils/       Formatação e eventos anônimos locais
Documentos/    Planejamento e decisões
sql/migrations Reservado para migrações futuras
tests/         Verificações automatizadas
```

## Histórico: escopo original da Fase 0

Incluído:

- catálogo público demonstrativo;
- filtros por busca, categoria e disponibilidade;
- categorias mock: shapes, rodas, tênis e roupas/camisas;
- atributos específicos por categoria:
  - shape: largura em polegadas;
  - roda: diâmetro em mm;
  - tênis: numeração;
  - roupa/camisa: tamanho de roupa por medida;
- registro local de eventos anônimos básicos em `localStorage`: entrada, continuar sem login, início de login e visualização de produto;
- pasta `frontend/assets/images/hero` com a imagem institucional `tela_login.png` da tela inicial.

Fora do escopo nesta fase:

- Supabase;
- autenticação real;
- banco de dados;
- upload;
- permissões;
- pagamento;
- estoque persistido;
- módulos funcionais do Hub como terminal, mapa, SQL View ou pipelines.

## Imagens e tipografia

O acesso usa composição limpa com formulário sobre fundo claro. `tela_login.png` é um ativo institucional legado preservado e não é carregado pela interface MDS. Fotos de produtos mantêm proporção e cor originais.

Inter variável e Barlow Condensed 600/700 são distribuídas localmente com as licenças OFL. Fallbacks: Arial para conteúdo e Arial Narrow/Arial para títulos. Ethnocentric permanece apenas como arquivo legado, sem carregamento no tema.

## Configuração

`.env.example` contém apenas exemplos não sensíveis. Segredos reais devem ficar em `.env`, que está no `.gitignore`.

## Produção WEB-05

O frontend público continua em `https://ia-go.api.br` via GitHub Pages. A partir da WEB-05, o fluxo web de pagamento Mercado Pago não depende mais de FastAPI público: o navegador chama Supabase Edge Functions usando a configuração pública do Supabase e o JWT do usuário autenticado.

```text
https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/payment-engine
https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/payment-create
https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/payment-sync
https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/payment-cancel
```

O webhook de produção esperado no Mercado Pago passa a ser:

```text
https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/mercado-pago-webhook
```

O FastAPI permanece no repositório como referência funcional da migração e compatibilidade local. Para rodar o backend local opcional:

```bash
uvicorn backend.main:app --host 0.0.0.0 --port $PORT
```

Variáveis esperadas na hospedagem:

```env
ENVIRONMENT=production
CORS_ORIGINS=["https://ia-go.api.br","https://www.ia-go.api.br"]
SUPABASE_URL=
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_ROLE_KEY=
PAYMENT_PROVIDER=mercado_pago_prod
MERCADO_PAGO_PUBLIC_KEY=
MERCADO_PAGO_ACCESS_TOKEN=
MERCADO_PAGO_WEBHOOK_SECRET=
MERCADO_PAGO_NOTIFICATION_URL=https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/mercado-pago-webhook
MERCADO_PAGO_PAYMENT_EXPIRATION_MINUTES=30
MERCADO_PAGO_POLL_INTERVAL_MS=3000
```

Não coloque `SUPABASE_SERVICE_ROLE_KEY`, `MERCADO_PAGO_ACCESS_TOKEN` nem `MERCADO_PAGO_WEBHOOK_SECRET` no frontend. O webhook de produção esperado no Mercado Pago é:

```text
https://ualnmcvgddofqvijzfjt.supabase.co/functions/v1/mercado-pago-webhook
```

Detalhes de deploy, secrets e checklist operacional estão em `Documentos/WEB05_SUPABASE_EDGE_FUNCTIONS_MERCADO_PAGO.md`.

## Preparação Fase 1

A Fase 1 foi preparada como artefatos SQL/documentação revisáveis. Este projeto não conecta nem altera o Supabase de produção automaticamente.

Arquivos:

- `sql/migrations/20260827_001_fase1_perfis_convites_rls.sql`
- `sql/bootstrap/bootstrap_primeiro_master.sql`
- `Documentos/fase1_bootstrap_supabase.md`

O Shopping é separado da Pesquisa e guarda somente `response_id` como referência lógica. Não copiar respostas individuais da Pesquisa.

Para bootstrap do primeiro master, o usuário precisa informar:

- UUID da conta já criada em `auth.users.id`;
- e-mail normalizado dessa conta;
- nome de exibição.

O primeiro master deve ser definido somente via SQL Editor depois que o usuário existir no Supabase Auth. Senhas ficam somente no Supabase Auth.

## Verificações Esperadas

- `py -m compileall backend tests`
- `py -m pytest`
- abertura local em `http://127.0.0.1:8010`
- health em `http://127.0.0.1:8010/health`
- health alternativo em `http://127.0.0.1:8010/api/health`
- documentação em `http://127.0.0.1:8010/docs`
- catálogo público em `http://127.0.0.1:8010/catalogo/`
