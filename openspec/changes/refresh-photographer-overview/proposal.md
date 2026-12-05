# Proposal

## Why

A direção Dourado Claro aprovada no Stitch reúne navegação, ações e indicadores em uma única composição. A Visão Geral é o primeiro recorte funcional dessa direção no painel autenticado do fotógrafo.

## What Changes

- Aplicar ao `/admin` a navegação lateral, o cabeçalho com busca de galerias e aparência, o fundo contínuo e a hierarquia da tela de referência.
- Organizar os cinco indicadores existentes em duas linhas no desktop, seguidos pelas etapas de publicação, galerias recentes, seleções e carteira.
- Preservar os atalhos existentes, o escopo da conta autenticada e os estados independentes da carteira. Adaptar a navegação para celular e teclado.
- Estender essa estrutura aos catálogos autenticados de Galerias e Clientes conforme suas referências no Stitch, com busca, apresentação responsiva dos registros e ações existentes.
- Clarear o fundo em Dourado Claro e manter a rolagem do editor de cliente dentro do próprio diálogo.
- Aplicar a direção a Vendas e pagamentos com os indicadores, filtros e ações financeiras existentes.
- Aplicar o visual de Nova galeria ao formulário inicial, com encaminhamento para as etapas existentes de configuração.
- Adaptar Notificações com filtros por destinatário, configurações e prévias de cada canal.
- Adaptar a lista e o formulário de Tabelas de preço progressivo, preservando versões, faixas e estados das tabelas.
- Aplicar o Stitch a Configurações, preservando seus grupos e formulários autorizados.
- Adaptar o resumo administrativo da Galeria pública, com capa, indicadores, pastas, clientes e ações existentes.
- Aplicar a direção visual à consulta de pedidos da galeria, mantendo snapshots e navegação operacional.
- Adaptar a primeira etapa do editor de galeria, com os mesmos modos de acesso e salvamento.
- Aplicar o visual à etapa Vendas do editor, com os controles de preço, recebimento e jornada existentes.
- Adaptar Detalhes e apresentação, mantendo capa, prévia, estados de processamento e configuração do título.
- Adaptar Imagens e pastas, preservando regras já implementadas de mídia, upload, saldo e arquivo frio.
- Aplicar o visual à etapa Clientes e acesso do editor, mantendo autenticação e vínculos existentes.
- Adaptar o detalhe administrativo da Galeria privada, preservando membros, mídias, uploads e ações existentes.
- Adaptar a consulta de preços herdados da Galeria privada ao Stitch, mantendo edição na origem.
- Adaptar o enquadramento da prévia administrativa da Galeria pública, mantendo a apresentação compartilhada e as proteções atuais.
- Aplicar a tela Suas galerias à biblioteca autenticada da cliente, mantendo os estados e as ações autorizados.
- Adaptar a Galeria da cliente ao Stitch, com destaque para a coleção, os prazos e a seleção real.
- Adaptar Minhas compras, mantendo os pedidos, comprovantes de estado e as entregas autorizadas.
- Retirar a tela avulsa Conferência de prévias e a navegação por UUID, conforme decisão do proprietário em 05/12/2026; preservar prévias nos fluxos de galeria.
- Adaptar a ampliação de foto da cliente à tela de visualização, preservando as funções e proteções da galeria.
- Adaptar a revisão do carrinho, os meios de pagamento disponíveis e o recibo de comunicação do PIX ao Stitch.
- Adaptar a entrada e a confirmação por WhatsApp ao Stitch, mantendo o fluxo autorizado de autenticação.
- Adaptar a recuperação do fotógrafo, a redefinição por link e a confirmação de e-mail, preservando os fatores existentes.
- Adaptar a conferência manual de PIX dentro do pedido ao Stitch, com os dados de comunicação disponíveis.

## Capabilities

O recorte de revisão de 04/12/2026 também integra o Monitor à navegação e hierarquia Stitch, com contexto técnico próprio, preservando capabilities, fontes, consultas e exportações.

O proprietário também definiu que futuros Tenants não devem ver referências a legados que nunca usaram. O filtro InfinitePay histórico passa a depender de evidência autoritativa do histórico da própria conta, preservando sua consulta somente leitura quando aplicável.

### Modified Capabilities

- `gallery-sales/operational-gallery-interface`: navegação e apresentação responsiva da Visão Geral, catálogos e consulta financeira do fotógrafo.
- `gallery-sales/original-gallery-experience`: apresentação responsiva da biblioteca autenticada da cliente.
- `auth`: apresentação acessível da entrada, da confirmação de acesso e das ações de conta.
- `deployment-operations/system-monitor`: apresentação Stitch do Monitor sem alterar autorização ou coleta.

## Impact

Estrutura visual do painel, dos catálogos, de Nova galeria, de Vendas e pagamentos, de Notificações e de Tabelas de preço, adaptada com estilos e fontes locais. Endpoints e permissões existentes são reutilizados. As etapas de edição de galerias, upload e checkout seguem em incrementos próprios.
