# Design

## Context

Biblioteca e galeria compartilham `ClientShell`. O tema é oferecido na barra global e os controles de sessão e push já existem.

## Decisions

Integrar os controles de tema existentes ao cabeçalho nessas rotas. Usar um disclosure nativo para o perfil e variantes por ícone para as ações de sessão e push, mantendo o padrão de outros consumidores. O sino usa o estado efetivo de inscrição e mantém consentimento, desativação, convite e mensagens atuais. Preservar rotas e quantidade no carrinho. Manter nomes acessíveis para os botões e textos visíveis na navegação.

A galeria compartilhada autenticada tem cabeçalho próprio e também usa o componente comum após carregar a galeria. O link de volta para Minhas galerias fica no logotipo. Em telas muito estreitas o cabeçalho pode ocupar duas linhas.
