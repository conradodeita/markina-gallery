## Why

O proprietário usa superfícies globais distintas das telas de fotógrafo e cliente. O diretório de contas precisa da mesma qualidade de apresentação e responsividade, com identificação clara do papel e preservação dos limites de acesso.

## What Changes

- Inventariar as superfícies do proprietário e sua correspondência com o catálogo Stitch.
- Adaptar o diretório e o resumo da conta dentro da página Plataforma, com busca, paginação, estados e dados mínimos já existentes.
- Adaptar a auditoria administrativa e os registros de armazenamento externo.
- Adaptar edição, prévia, publicação explícita e histórico de aceite dos Termos.
- Dar tratamento visual próprio à liberação de endereço e à suspensão ou reativação da conta.
- Destacar as consultas e etapas existentes de suporte ao autenticador e recuperação assistida.
- Adaptar o ciclo de encerramento e recuperação, com estados, progresso de mídia e ações protegidas.
- Preservar a consulta explícita e a revisão de acesso do proprietário.
- Integrar a rota Plataforma ao shell Dourado Claro do redesign, com navegação lateral, cabeçalho e contexto de proprietário, sem alterar o controle de acesso do console.

## Capabilities

### Modified Capabilities

- `platform-admin/owner-console`: apresentação do diretório e do resumo de conta do proprietário.

## Impact

Frontend de `/admin/platform`, após autorização de leitura. A administração de créditos permanece em rota própria e não integra estes recortes. A mudança não introduz endpoints, permissões, mutações ou configuração de produção.
