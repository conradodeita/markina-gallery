# Proposal

## Why

A prova open source aprovada usa Restic e Rclone no backup global e também no fluxo sintético de arquivo frio, mas a `main` ainda define `GoogleDriveMediaArchiveStorage` como o único adapter de mídia implementado. É necessário implementar e provar localmente como Rclone crypt atende ao mesmo contrato sem criar uma segunda fila, catálogo, billing ou regra de retenção.

## What Changes

- Implementar um adapter Rclone crypt isolado para `MediaArchiveStorage`, exercitado somente com fixtures sintéticas `crypt → local` ou processo falso, mantendo compatibilidade com o executor e o adapter Google Drive existentes.
- Reutilizar o catálogo, chave opaca por objeto, propriedade e autorização tenant-scoped, readback integral e ciclo comercial de `add-gallery-media-archive`.
- Aplicar a decisão do proprietário de 27/11/2026: cada nova recuperação paga concede 30 dias fixos a partir da recuperação íntegra; o prazo inicial da pasta e a janela pré-arquivo permanecem inalterados, e recuperações já contratadas preservam o prazo registrado. O tenant deve ver progresso efetivo; o débito ocorre somente após promoção bem-sucedida e não há SLA de duração. As opções 7/14/30 dias são evidência histórica, não regra para novas recuperações. Resultado incerto permanece com reserva em `reconciliation_required`; esta proposta não adiciona ação/API para resolver esse estado.
- Exigir transferência em blocos limitados, operações Rclone fixas, identidade/namespace de mídia próprios e falha fechada em config, metadados ou listagem inválidos.
- Registrar a decisão do proprietário de 26/11/2026: Drive e Rclone coexistem por objeto; objetos já arquivados no Drive permanecem lá, sem migração automática; manifesto v1 e registro legado sem provider continuam no Drive, sem fallback. Novas gravações Rclone exigem identidade explícita por objeto.
- A change inclui uma implementação local aditiva do binding `provider_id` no catálogo e no manifesto v2, com seleção/resolução sintética por tenant e migration versionada. O ID identifica um binding estável e tenant-scoped; execução da migration em banco persistente, backfill, identidade histórica e seleção operacional continuam sujeitos a revisão e autorização próprias.
- Manter o provider sem seleção/ativação no runtime por padrão. A implementação local não escolhe conta/remote nem fecha os gates externos da seção 1; nenhuma credencial real, Drive, OAuth, rede, banco compartilhado ou produção será usada.

## Capabilities

### New Capabilities

- `media-storage/rclone-media-archive-storage`: contrato observável do provider Rclone crypt para objetos frios tenant-scoped.

### Modified Capabilities

- `media-storage/gallery-media-archive`: preservar as regras existentes de ownership, isolamento, integridade, créditos, prazos e ausência de expurgo automático; acrescentar somente a compatibilidade com o provider injetado quando aprovado.

## Impact

- Ponto de extensão: `MediaArchiveStorage` e os fluxos existentes de execução de arquivo e recuperação.
- Código desta fase local: binding/seleção tenant-scoped, resolução por `provider_id` e adapter Rclone isolado com testes sintéticos. O adapter não é registrado no worker; configuração operacional, deployment e ativação permanecem fora do escopo e desabilitados.
- Restic continua no repositório cifrado de backup global; mídia usa configuração, chave, raiz/prefixo e namespace separados, mesmo quando ambas as rotinas usam Rclone.
- O contrato atual recebe somente `remote_id` em leitura/exclusão e injeta um storage por operação. A decisão do proprietário define coexistência por objeto e default Drive para registros legados; esta change implementa localmente `provider_id` aditivo no catálogo e por item em manifesto v2, com roteamento por objeto sem alterar a assinatura do protocolo. Resolução e compatibilidade v1/v2 podem ser exercitadas localmente. A migration não foi aplicada em banco persistente e qualquer execução/backfill, configuração real ou ativação operacional aguarda gates próprios.
- Dependência de decisão/revisão: identidade e raiz do remote de destino, custódia de configuração/chaves, pin compatível com o runtime e forma autorizada de composição. Até esses gates serem resolvidos, não configurar remote, selecionar nem ativar o provider no runtime; o adapter local usa somente configuração sintética descartável.
