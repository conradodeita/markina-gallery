# Design

## Context

Ver proposal.md. A main `f5697b30` preserva `.gallery-organization-panel` com três colunas mínimas (220 px, 160 px e texto), mas o novo `.mediaControls` a coloca em meia largura no desktop. A orientação fica comprimida/deslocada. Na etapa 05, a área de ações flex pode encolher e quebrar com nome longo. O formulário de pacotes usa `type=number` e edição direta de `price_cents`; já existem parser/formatação monetária em `galleries/pricing-rules.ts`.

## Goals / Non-Goals

**Goals:** quatro ajustes pontuais no frontend. **Non-Goals:** redesenhar o editor, alterar vínculo de clientes, API financeira, moedas permitidas, autenticação WhatsApp ou publicação operacional.

## Decisions

1. Restringir o ajuste da Organização ao módulo do editor: uma coluna em larguras pequenas, controle/prévia em duas colunas quando o painel comportar, orientação em linha inteira abaixo. A seletividade local evita alterar outros formulários globais.
2. Na etapa 05, permitir quebra do nome e reservar a largura das ações sem encolhimento; em celular estreito, permitir que o grupo de ações passe inteiro à linha seguinte, dentro do card. Manter nome completo, telefone e nomes acessíveis dos botões.
3. Estado de preço no formulário passa a representar texto em unidade monetária, exibido com duas casas e vírgula na edição. Reutilizar parser decimal existente; converter para `price_cents` somente ao montar a requisição. Vazio permanece `null`, zero/inválido é rejeitado, senha/TOTP/request_id e campo ISO permanecem. Exemplo contratual `10,50 → 1050`.
4. Substituir a orientação WhatsApp exatamente pela redação enviada, inclusive sua grafia, sem modificar funções ou promessas técnicas de armazenamento implementadas.

## Risks / Trade-offs

CSS em componente não é validado por JSDOM → conferir desktop e celular com APIs sintéticas. Conversão financeira → testar payload em criação/edição, valor vazio e rejeição de zero/texto inválido, sem suíte backend. Preservar trabalho raiz e evitar limpeza fora de escopo.
