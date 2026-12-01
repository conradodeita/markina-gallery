## Context

A web de produção está na imagem `580817c2e2e5915d1618da20bb10b484f8fddd7a0adffad43c34e737c45ee46d`; a API, em `daf398d352b26c299c4f5c077a338e90bb230a2620e4f0d57d0581e64a04a890`. Inventário SSH somente-leitura confirmou ambos saudáveis. A base e93c1bb4 contém a fonte web do hotfix anterior. A API será comparada ao módulo efetivamente carregado antes do empacotamento.

## Goals / Non-Goals

**Goals:** filtros claros, seletor de carrinhos, compatibilidade dos consumidores atuais e deploy isolado.

**Non-Goals:** alterar estados financeiros, confirmar pagamentos, modificar checkout/carrinho, recuperar uploads incompletos, implementar SaaS ou integrar mudanças locais.

## Decisions

- Manter situação e origem como dimensões combináveis. Agrupar as opções de situação em seleção e pedidos; expandir o filtro existente de provedor para mostrar os dois meios Mercado Pago. Evita repetir todos os estados financeiros para cada meio.
- Usar `financial_status=open_selections` como filtro de leitura, sem novo estado persistido. Consultar seleções pelo mesmo contrato de Todos; nenhum pedido é retornado. Um carrinho não possui provedor/meio: a interface limpa e desabilita origem nessa situação. Consultas API contraditórias retornam vazio, sem inventar atribuição financeira.
- Acrescentar `payment_method=pix|credit_card` opcional aos dois endpoints; comparar o método da projeção financeira já existente, junto ao provedor. Sem parâmetro novo, manter exatamente o contrato anterior.
- CSV de seleções sem pedido retorna 204, pois exporta pedidos financeiros; nunca transformar carrinhos em vendas.
- Preservar o filtro inicial de pendências, paginação, atalhos contextuais, controle de tenant, auth e capacidades de confirmação.
- API candidata derivada da imagem ativa com substituição apenas de main.py após prova de hash/AST. Web recompilada da fonte comprovada usando runtime/dependências atuais. Publicar primeiro API compatível e depois web, sob lock global existente, com modelos efetivos protegidos e rollback individual.
- Avaliação de refatoração: alteração restrita aos filtros; não há justificativa para reorganização do painel ou pipeline financeiro.

## Risks / Trade-offs

- Recriação individual de API/web pode causar breve indisponibilidade desses serviços; workers e proxy permanecem. Conferir ausência de uploads ativos antes da API e saúde após cada troca.
- Seleções abertas usam a consulta já existente, inclusive regras de preço e período. Não ampliar o significado de carrinho nem mudar itens selecionados.
- A branch base inclui alterações históricas além do hotfix; somente arquivos fonte permitidos entram nos pacotes/imagens. Não publicar a branch inteira como release SaaS.
- As worktrees de desenvolvimento ficam intactas. Uma futura integração deverá reaplicar este patch para não regredir os filtros; sincronização/arquivo desta change ficam após revisão humana.
