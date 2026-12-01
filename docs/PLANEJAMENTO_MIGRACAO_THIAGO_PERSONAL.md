# Thiago Bustamante Personal — Plano de migração

## Entrega

O cliente abre o site, preenche a anamnese e recebe uma confirmação. A ficha chega à área interna, onde Thiago revisa o resumo, registra seu raciocínio profissional e baixa um PDF da marca para o primeiro encontro. Nas próximas avaliações, Thiago lança as medições, incorpora os dados da bioimpedância e entrega ao aluno um PDF próprio com a evolução entre datas.

Este documento orienta uma implementação em fases. O domínio é ilustrativo até confirmar disponibilidade, registrar e configurar DNS.

| Rota | Acesso | Função |
|---|---|---|
| `/` | Público | Entrada da anamnese, cinco etapas, revisão, envio e confirmação. Cabeçalho com a marca e acesso discreto à área profissional. |
| `/login` | Público | Login por e-mail e senha, recuperação de acesso e redirecionamento para `/relatorios`. |
| `/relatorios` | Thiago autenticado | Caixa de entrada de anamneses, vínculo com alunos, revisão, geração e download dos PDFs. |
| `/acompanhamento` | Thiago autenticado | Cadastro e histórico de avaliações, lançamento de dados, importação da bioimpedância e seleção das datas a comparar. |

O cliente não precisa criar conta para enviar a ficha. O MVP entrega o PDF por download interno, para o Thiago compartilhar pelo canal dele. A área privada terá navegação entre Relatórios e Acompanhamento.

## Fase 0 — Inventário e preparação

- Trabalhar a partir de `C:\dev_yc\versionador_ambientes\ambiente_homologacao\streamlit_thiago`. Conferir o checkout, o README, as migrações e as alterações locais antes de editar. Manter o Streamlit executável até validar a aplicação nova.
- Usar `anamnese/domain/questionario.py` como fonte do questionário, `anamnese/domain/schemas.py` como referência das validações, `anamnese/services/` para mapear os fluxos existentes e `anamnese/assets/logo_thiago.png` como logo oficial. Confirmar os caminhos no checkout.
- Inventariar alunos, fichas, pareceres e convites do PostgreSQL antigo. Se houver dados válidos que precisem seguir, preparar importação idempotente com preservação de UUIDs, datas, versão das perguntas e vínculos, validar contagens e amostras. Mapear o profissional de origem para a nova identidade. Se a base for apenas de testes, iniciar limpa.
- Confirmar a referência exata do projeto Supabase do Iago System de teste, quais outras aplicações dependem dele e quais credenciais e permissões estão disponíveis. Conferir limites de banco, arquivos e tráfego, política de backup e comportamento do plano gratuito antes da entrada em produção.
- **Aceite:** catálogo e regras mapeados, projeto de destino identificado e estratégia de dados antigos registrada.

## Fase 1 — Fundação web e PostgreSQL no Supabase

- Usar Python com FastAPI, templates HTML, CSS compartilhado e JavaScript modular. Servir páginas e API na mesma origem. Usar SQL parametrizado do backend para o PostgreSQL do Supabase, com SQLAlchemy/psycopg e migrações Alembic próprias. Configurar a conexão TLS e o modo de conexão compatível com o ambiente de hospedagem. Separar credencial de migração da credencial de execução.
- Reutilizar o mesmo projeto Supabase do Iago System **de teste** com schema exclusivo `thiago_personal`, fora dos schemas expostos pela API de dados. Qualificar objetos nas migrações e manter a tabela de versões no schema próprio. Conceder ao papel SQL da aplicação somente os acessos necessários aos objetos do Thiago. Verificar os privilégios efetivos herdados de PUBLIC. O uso compartilhado exige testar ida e volta da separação entre aplicações e manter as migrações restritas ao novo schema.
- Usar Supabase Auth para e-mail e senha, com provisionamento controlado do Thiago e autorização por UUID em uma tabela `profissionais` própria. Contas de outros apps no mesmo Auth não recebem acesso. Fazer autenticação e autorização no servidor em cada rota, API e download privado. Usar cookie de sessão HttpOnly, Secure em HTTPS, SameSite e proteção CSRF nas mutações. Implementar logout, expiração, recuperação de senha e limitação de tentativas sem expor existência da conta. Evitar ajustes globais de Auth que afetem os demais apps e validar destinos de recuperação.
- Usar armazenamento privado dedicado para laudos e PDFs, com acesso concedido pelo backend após autorização. Separar ambientes por configuração e dados. Usar dados fictícios na homologação. Manter segredos no servidor e fora do Git.
- **Aceite:** login redireciona para Relatórios, recuperação e logout funcionam, sessão ausente e usuário de outro app não acessam dados, e o Iago System continua funcionando após as migrações.

### Estrutura de referência

```text
app/
  main.py
  routers/            auth, anamnese, relatorios, acompanhamento
  domain/             questionario, avaliacoes, comparacoes
  services/           submissao, bioimpedancia, pdf, resumo
  db/                 conexao e persistencia
  templates/          paginas e modelos PDF
  static/             css, js e marca
migrations/
tests/
```

| Entidade | Conteúdo |
|---|---|
| `profissionais`, `alunos` | Identidade autorizada, cadastro e contatos. |
| `anamneses`, `pareceres` | Ficha original versionada, revisão e observações com autoria. Vínculo com aluno confirmado por Thiago. |
| `avaliacoes`, `medicoes`, `etapas_teste` | Data, aluno, método, local/lado, unidade, valor e linhas do teste progressivo. |
| `arquivos`, `resultados_bioimpedancia` | Referência privada ao original, origem, valores extraídos, correções e confirmação. |
| `relatorios` | Tipo, fontes e versões, estado, conteúdo aprovado, autor e arquivo. |

## Fase 2 — Anamnese pública

- Aplicar o mockup escuro aprovado. Usar grafite, verde-lima nos estados ativos e no botão principal, logo oficial e foto de treino escurecida com direito de uso. Em desktop, formulário em duas colunas e foto lateral. Em celular, uma coluna, texto legível e indicador horizontal compacto com o nome da etapa atual. Criar tokens e componentes compartilhados para inputs, foco, erros, botões, tabelas e navegação.
- Manter a ordem horizontal **Dados pessoais → Saúde → Dor e mobilidade → Rotina → Objetivos**, com revisão após a quinta etapa. Migrar opções, campos condicionais, exames opcionais, valores zero e os requisitos de nome, contato, objetivo e descrição quando for Outro. Usar a validação do backend como referência para a validação de interface.
- A raiz permite inscrição de novo cliente sem convite obrigatório. Se houver fluxo por convite em uso, tratar a compatibilidade à parte, sem exigir convite para o novo fluxo. Enviar para fila privada e confirmar recebimento somente após gravação. Usar idempotência e limitação de envio. Fazer vínculo ou cadastro pelo painel, com conferência manual de possíveis duplicidades. Preservar a ficha original após a associação.
- Mostrar aviso de privacidade antes do envio, com finalidade, acesso, retenção e contato. Evitar persistir respostas sensíveis no navegador por padrão ou incluí-las em logs e ferramentas de analytics.
- **Aceite:** ficha fictícia percorre as cinco etapas no desktop e celular, pode ser revisada, aparece uma vez na fila e o público recebe apenas confirmação genérica.

## Fase 3 — Relatórios e PDF do primeiro encontro

- Construir a caixa de entrada com estados recebida, em revisão e aprovada. Permitir buscar e abrir ficha, vincular aluno, registrar observações e visualizar um rascunho gerado após o envio. Preservar pareceres existentes se estiverem em uso.
- Incluir no PDF identificação necessária, data, objetivos, rotina, histórico relevante, pontos a confirmar e um espaço para Thiago registrar sua proposta inicial e a justificativa do treino. O texto profissional é revisado antes de gerar a versão de entrega.
- Renderizar no backend a partir de HTML/CSS de impressão com logo, cabeçalho, rodapé, contraste e paginação em A4. Usar papel claro com detalhes grafite e verdes da marca. Guardar versão imutável aprovada, data, autoria e a ficha que originou o documento.
- Garantir geração com texto manual e resumo por regras. Usar tarefas persistidas e reprocessáveis se a geração rodar em segundo plano, com deduplicação por tipo, fonte e revisão.
- **Aceite:** a anamnese enviada vira um rascunho pronto para revisão, e Thiago consegue baixar o PDF aprovado antes do encontro.

## Fase 4 — Acompanhamento e bioimpedância

- Selecionar aluno e data, salvar rascunho e confirmar avaliação. Guardar valores com precisão decimal, aceitar vírgula na entrada e preservar unidade, método e fonte.
- **Dobras cutâneas em mm:** peitoral, tríceps, bíceps, abdômen, coxa, panturrilha e cintura.
- **Perimetria em cm:** peitoral, cintura e quadril, além de bíceps, coxa e panturrilha por lado. Testar assimetria com bíceps 31,5 cm à esquerda e 30,5 cm à direita.
- **Teste progressivo:** idade e peso registrados no teste, protocolo e unidade da velocidade, linhas com minuto, velocidade e frequência cardíaca em bpm. Aceitar FC ausente como nula. Para a amostra, validar minuto 5 com 112 bpm, minuto 11 com 173 bpm e minuto 12 sem FC. Guardar 12 METs como resultado informado e permitir registrar VO₂, unidade e método quando houver resultado validado. Não inferir VO₂ medido a partir de velocidade ou METs.
- **Bioimpedância:** permitir upload opcional do laudo original em armazenamento privado e entrada manual de métricas. Depois, testar extração de texto de PDF e OCR como alternativa para imagens ou digitalizações. Exibir original e valores lado a lado para conferência antes de salvar. Priorizar peso, massa muscular esquelética, massa de gordura, percentual de gordura, massa livre de gordura e água corporal, sempre com unidade e origem. A amostra traz peso de 79,1 kg na bioimpedância e 79 kg no teste. Preservar ambos com suas fontes.
- Validar tipo e tamanho do arquivo, restringir downloads, e manter o lançamento manual utilizável quando um formato não for reconhecido.
- **Aceite:** registrar uma avaliação fictícia completa inspirada no exemplo, corrigir um valor extraído, consultar o histórico e abrir o original somente pela área autenticada.

## Fase 5 — PDF de evolução

- Usar a primeira avaliação como linha de base por padrão e permitir escolher as duas datas explicitamente. Comparar valores absolutos por mesmo indicador, lado, unidade e método compatível. Calcular diferença como atual menos anterior em Python. Para percentuais como gordura corporal, exibir a diferença em pontos percentuais. Mostrar ausência de dado e diferenças de protocolo de forma explícita. Dobras manuais e bioimpedância entram como fontes complementares, com séries distintas.
- Montar o PDF da marca com período, medidas por data, diferenças, gráficos de tendência quando houver histórico suficiente, resultados do teste e observações do Thiago. Se houver apenas uma avaliação, emitir relatório inicial sem variação. Usar o laudo da máquina como insumo privado. O PDF entregue ao aluno usa o layout do Thiago e apresenta os valores de origem conferidos, sem anexar automaticamente o laudo.
- Permitir prévia, aprovação, download e emissão de nova versão após correção, preservando o PDF que já foi entregue.
- **Aceite:** duas avaliações fictícias geram comparação rastreável, com unidades e origens corretas. Testar também avaliação única, período sem medida, protocolos diferentes e impressão em mais de uma página.

## Fase 6 — Piloto com ChatGPT via API

### Contrato preparado na fase 3

- A fonte do contrato `primeiro-encontro-v1` é `app/report_analysis.py`. A entrada tem `versao` e `respostas`, com `pergunta_id`, `valor` e `unidade` (nula quando inaplicável). A lista permite apenas respostas estruturadas do catálogo necessárias para o encontro. Nomes, contatos, endereços, identificadores diretos e texto livre ficam fora dessa entrada.
- A saída tem `versao`, `resumo`, `pontos_a_confirmar` e `plano_inicial`. Cada lista contém objetos com `texto` limitado a 500 caracteres e `perguntas_ids` que devem pertencer à entrada desta análise. Valide tipos, campos extras, limites, versão e referências com o mesmo modelo usado pelas regras Python. Respostas da ficha são dados. A saída sugere tópicos para conversar, rotina a discutir e próximos passos para o encontro.
- O backend monta o PDF com HTML/CSS e texto escapado. O profissional pode ler, modificar ou descartar a sugestão antes de aprovar o documento. Diagnóstico, tratamento médico, prescrição automática e decisão sobre o treino ficam fora da análise. Registre origem e versão do contrato e, no piloto, modelo e versão do prompt. Mantenha identificadores, segredos e conteúdo da ficha fora dos logs.
- O exemplo de configuração já traz `THIAGO_AI_ENABLED=false` e `OPENAI_API_KEY=`. Na fase 6, peça ao Yago que preencha `OPENAI_API_KEY` diretamente no `.env.thiago` privado ao testar. Use a integração exclusivamente no servidor. Comece com dados fictícios, mantenha regras e edição manual disponíveis em falha e valide finalidade, minimização, tratamento e retenção com o responsável antes de dados reais. A fase 3 funciona sem chave.

É um bom teste para redigir uma síntese em linguagem clara e no tom do Thiago. Usar a mesma base de números e diferenças calculados pelo Python, em um piloto com dados fictícios. Avaliar o ganho de tempo na revisão e a fidelidade ao conjunto de dados.

1. Enviar somente os indicadores selecionados, diferenças calculadas e contexto indispensável. Usar um identificador de avaliação sem nome ou contato. Começar com texto e tabelas validadas, sem enviar o PDF bruto.
2. Pedir resposta estruturada com resumo, observações e perguntas para revisão, ligadas a IDs de indicadores da entrada. Validar a estrutura e as referências. Manter os números do PDF renderizados a partir da base estruturada. Evitar conclusões clínicas, prescrição automática ou relações causais sem evidência.
3. Expor o texto como rascunho editável. Thiago confirma o que entra no PDF. Registrar modelo, versão do prompt, versão das entradas e decisão editorial. Evitar registrar dados pessoais em logs de API.
4. Usar uma opção de configuração para ativar a IA, com limite de custo, timeout e nova tentativa controlada. Se falhar, manter a geração padrão e edição manual disponíveis.
5. Antes de dados reais, verificar com o responsável pelo tratamento as condições de privacidade, retenção e tratamento pelo provedor, considerando que a ficha contém informações de saúde. Validar a adequação do projeto Supabase compartilhado e das permissões de seus administradores para produção.
- **Aceite:** os dois PDFs funcionam com IA desligada. Com o piloto ativo, dados ausentes continuam ausentes, referências inválidas são rejeitadas e nenhum texto gerado chega ao aluno sem revisão.

## Fase 7 — Homologação, domínio e entrega

- Homologar com Thiago em desktop e celular. Fazer o percurso completo com dados fictícios: envio público, login, revisão, primeiro PDF, duas avaliações, anexo, comparação e PDF de evolução.
- Conferir isolamento no projeto compartilhado, URLs privadas, sessão, recuperação, bloqueio após logout, vazamento de dados por logs, falhas de upload, reenvio e reprocessamento. Testar backup e restauração de dados e arquivos do Thiago sem restaurar o banco inteiro sobre os outros aplicativos.
- Hospedar a aplicação Python, configurar segredos, domínio definitivo, DNS, HTTPS e redirecionamento entre www e domínio principal. Ajustar a URL de recuperação ao domínio escolhido. Definir como cuidar de retenção, exclusão e suporte operacional.
- Virar o link oficial depois da homologação. Se houver migração de fichas reais, fazer carga final e validar totais e amostras antes de liberar. Documentar como reverter a publicação e reconciliar envios recebidos após a virada.
- **Aceite final:** Thiago abre o site público, recebe a ficha na área privada, apresenta seu PDF no primeiro encontro e consegue entregar um PDF de evolução com suas medições e os dados confirmados da bioimpedância.

## Como o Codex deve conduzir a implementação

Começar pelas fases 0 e 1. Entregar cada fase com os arquivos alterados, comandos de execução no Windows, verificações realizadas e pendências comprovadas. Testar cada fluxo pela rota real. Usar a implementação do Streamlit como referência funcional e manter o questionário em um catálogo único. Se faltar acesso ao Supabase de teste, preparar e validar localmente os componentes independentes e informar qual conexão ou autorização falta antes de aplicar migrações remotas.
