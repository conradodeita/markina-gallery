## Context

A rota `/admin/credits` atende fotógrafo e proprietário. O catálogo Stitch acessível não tem protótipo exclusivo do proprietário. Este recorte usa o mesmo sistema de apresentação do Console SaaS e componentes existentes.

Em 28/11/2026, a inspeção local confirmou que a rota ainda usava o `admin-frame` de navegação superior. O pedido do proprietário estende o shell Dourado Claro à rota compartilhada. A variante de Créditos reutiliza a navegação lateral e o cabeçalho, mas mantém rótulos neutros, pois a shell monta antes de `GET /api/admin/credits/capabilities` distinguir o ramo; a página continua decidindo quais painéis montar.

## Decisions

- Montar os painéis globais somente no ramo autorizado por `GET /api/admin/credits/capabilities`. Preservar o fluxo de carteiras e compras dos fotógrafos.
- A página usa título neutro enquanto a capability é consultada. Após a resposta, o ramo global identifica a área do proprietário e as operações de pacotes, carteiras e revisão; o ramo do fotógrafo preserva o título e o texto de sua carteira.
- No catálogo, alinhar cartões por item e separar configuração do pacote da confirmação com senha e código. Manter `GET/POST /api/admin/platform/credit-packages` e `PUT /api/admin/platform/credit-packages/{id}`, campos em centavos, moeda, estados, revisão da intenção e dados de confirmação.
- Nas carteiras, manter busca/detalhe em `/api/admin/platform/credit-tenants`, fila e histórico financeiro em `/api/admin/platform/credit-purchases` e concessão/revogação em `/api/admin/platform/credit-grants`. Destacar conta, escopo, feedback e controles condicionais sem alterar a montagem, sequência ou payload da ação.
- A recuperação de mídia do proprietário continua vinculada à carteira selecionada. Apresentar os estados informados na resposta, preservando reautenticação e regras de nova tentativa. Depois de solicitar nova tentativa, a recarga da carteira substitui o aviso local pelo novo estado retornado.

## Risks / Trade-offs

Todas as evidências de ações financeiras usam respostas interceptadas. Os novos estilos ficam estritamente no ramo global da página e nos componentes exclusivos.
