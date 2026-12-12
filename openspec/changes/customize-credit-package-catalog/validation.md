# Validação local

## Estado

Implementação local preparada sobre `807ac349665b3435916d98707ad6af721a17a50c`. O proprietário autorizou a implementação do catálogo global editável. Cada tenant elegível recebe os pacotes ativos e os vê com sua própria paleta. As validações usam dados sintéticos e o ambiente local.

## Persistência e autorização

- PostgreSQL 17.12 descartável. Aplicada a cadeia até `20261209_0136` com proprietário sintético. Um pacote ativo criado antes de `20261211_0137` persistiu com os mesmos preço e créditos após o upgrade. Foi possível gravar e reler um benefício com ícone e selo. O downgrade foi recusado com a personalização gravada e a revisão permaneceu em `20261211_0137`.
- O contrato foi verificado por testes de gravação por proprietário, leitura pelo fotógrafo, recusa de mutação pelo fotógrafo, preservação em atualização legada, limpeza opcional, limites, identificadores aceitos e replay. A evidência de idempotência de um payload antigo conserva o digest anterior.
- O recorte de catálogo, autorização, dados comerciais da compra e regressões de checkout passou com 18 casos em SQLite. Em um PostgreSQL 17.12 local novo, a prova de edição e leitura de apresentação exercitou o mesmo teste de contrato da API e o teste `test_postgres_package_audit_action_and_replay` passou separadamente.
- O primeiro ensaio alargado por PostgreSQL identificou que a fixture compartilhada exige a porta local 15470. O cluster exclusivo foi ajustado para essa porta, após verificação de disponibilidade. A segunda execução ampla foi interrompida para priorizar o recorte de catálogo, autorização, snapshot e checkout do proprietário. A evidência da API vem das execuções focadas e do ensaio da migration.

## Interface e checkout

- `vitest run app/admin/credits app/theme-control.test.tsx app/appearance-bootstrap.test.ts` validou 70 testes. A cobertura inclui edição pelo proprietário, preservação monetária, renderização de conteúdo como texto simples, resumo persistido, PIX e cartão via provedor simulado.
- `npm run build` passou com compilação e typecheck. ESLint passou sem avisos nos arquivos alterados. O lint completo reportou 32 avisos nos arquivos preexistentes e zero erros.
- `npm run check:appearance-contrast` passou em dez paletas nos modos Claro/Escuro. A análise do catálogo mediu os pares de cores nas extremidades das superfícies com mínimos de 9,92:1 para texto principal, 6,27:1 para texto secundário, 6,09:1 para ação destacada, 7,47:1 para ícone, 5,83:1 para foco e 5,40:1 para bordas dos cartões. O degradê de base foi verificado com as declarações opcionais de desfoque desativadas.
- Na rota real `/admin/credits`, com API interceptada pelo Playwright, conferidos dispositivos por emulação e temas por atributos da aparência. Foram usados 320 × 700, 390 × 844, 820 × 1180 e 1440 × 900 pixels, tela baixa de 780 × 390 e reflow equivalente ao zoom de 200% de 1440 × 900 para 720 × 450. Nas larguras típicas de celular, tablet e desktop, a grade usou uma, três e quatro colunas. Ações da mesma linha ficaram alinhadas.
- Chrome 158, Edge 158 e Firefox 162 passaram no ensaio com toque, teclado, retorno do foco ao card, controles no diálogo com rolagem interna, ausência de overflow horizontal e textos nos limites. O checkout mostrou o preço preparado pela API mesmo quando diferia do preço do catálogo. A seleção, a abertura e o fechamento do diálogo ocorreram sem submissão de pagamento.
- WebKit 27.2 passou com um proxy sintético local após receber respostas HTTP 500 intermitentes durante a interceptação de rede do Playwright. A repetição cobriu as mesmas larguras, reflow, textos no limite, toque e teclado. O navegador executado foi o build WebKit do Playwright em Windows.
- O CSS substituiu somente as antigas regras dos cartões e do checkout da área Créditos. Os seletores removidos foram conferidos contra seus consumidores. O formulário do proprietário e a indicação de disponibilidade continuam usando os controles da plataforma.

## Conferência de continuidade

Executar os grupos `test_photographer_credits.py`, `test_owner_credit_mutations_postgres.py`, `test_tenant_credit_browse.py`, `test_mercadopago_credit_purchases.py` e `test_tenant_credit_purchase_postgres.py` com banco PostgreSQL sintético exclusivo `pyp_photographer_test` em loopback na porta prevista pelas fixtures. Para o teste dedicado de auditoria PostgreSQL, a fixture aceita outra porta local por `PHOTOGRAPHER_TEST_DATABASE_PORT`. O ensaio de migração parte de `20261026_0090` com o proprietário de teste, passa pela revisão anterior, registra um pacote sintético e valida a leitura após a revisão nova.

A conferência visual pode ser reproduzida com respostas sintéticas para carteira, autorização, catálogo, preparação e endereço do pagador. Variar a largura disponível, inspecionar a quantidade de colunas e alinhamento dos botões e percorrer foco e rolagem no diálogo. A verificação da integração com a conta recebedora e a publicação seguem o fluxo operacional autorizado do projeto.

## Integração e publicação

Em 11/12/2026, a origem `main` ainda apontava para `807ac349665b3435916d98707ad6af721a17a50c`, com [CI concluída com sucesso](https://github.com/conradodeita/markina-gallery/actions/runs/48857168425). O [último recibo de publicação conferido](https://github.com/conradodeita/markina-gallery/actions/runs/48866364067) registra `published_verified` para o produto no schema `20261209_0136`. É uma evidência datada, sujeita à conferência do runtime antes de qualquer nova publicação.

Na revisão de integração foi reproduzida a abertura automática do modal ao carregar uma compra ativa. A correção preserva o acesso à carteira e ao catálogo, reúne compras ativas e registros recentes pelo ID e permite a retomada de compras fora dos 20 registros recentes. Validação focada de página/checkout com 20 testes aprovados, ESLint focado sem avisos, build Next.js e typecheck aprovados.

O smoke offline da CI confirmou a cadeia 0135→0136→0137, o SQL das três colunas novas e a recusa do executor histórico 0134. No PostgreSQL descartável, passaram nove ensaios históricos e seis ensaios da cadeia atual e dos demos, sem skips nessas rodadas. O recorte sem URL de PostgreSQL passou 32 casos e pulou os cinco cobertos em PostgreSQL. Os executores operacionais preservaram seus contratos históricos. Também passaram os 45 contratos locais de CI, Ruff, OpenSpec estrito na versão 1.14.0 e a varredura Gitleaks do diff.

A migration do catálogo `20261211_0137` coloca a mudança no escopo protegido de `scripts/classify_prod_release.py`. O workflow anterior de expansão facial tem escopo fixo para 0136. Publicar este delta exige um caminho protegido específico para API/web e a expansão 0136 → 0137.

A entrada documentada na última expansão é `127.0.0.1:8080` e o subdomínio é `markina.pickyourpic.com.br`. O GitHub reporta regras de revisor obrigatório e política de branch no ambiente `production`. O plano operacional depende de inventário atualizado sobre a aplicação e a entrada existentes, incluindo porta e subdomínio, schema, imagens, estado dos serviços, filas e vínculo de backup. Antes de executar, apresentar a compatibilidade do par antigo com o schema expandido, a estratégia de backup e troca limitada a API/web, os limites de indisponibilidade e o caminho de recuperação. A publicação aguarda a autorização específica do proprietário após revisão desse inventário e o gate do ambiente protegido.

A primeira CI da branch (48912819208) falhou no teste de recusa do grafo histórico. O job executava a partir da raiz e a revisão 0046 importa um módulo de app. O passo agora disponibiliza backend no PYTHONPATH. A reprodução focada e os testes de política passaram no Windows. Os demais testes POSIX do job dependem do runner Linux.
