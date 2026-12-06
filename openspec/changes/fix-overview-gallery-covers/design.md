# Design

## Context

Ver proposal.md. A revisão das imagens web/API confirmada via SSH read-only em 06/12/2026 é `d59ad96610cae503a5f6b9fc2ccca6ba903cdf71`; checkout remoto `492c141c` não é a revisão da imagem. O resumo retorna no máximo cinco galerias, sem capa, e o JSX escreve “Sem capa” incondicionalmente. O pipeline existente produz `thumbnail` (480 px) e `admin_preview` (2000 px). A retenção de capa no arquivo frio conserva `admin_preview`, podendo remover a miniatura comum.

## Goals / Non-Goals

**Goals:** completar os cards usando projeções e derivados existentes, mantendo o resumo independente de I/O de imagens e o painel independente da conclusão das imagens.

**Non-Goals:** novo pipeline/cache de imagem, reprocessamento, acesso de clientes a rotas administrativas, medição com mídia real, alteração de carteira ou de retenção.

## Decisions

1. Adicionar `cover_preview_url` em `recent_galleries`, reutilizando `_cover_preview_url` e acrescentando `size=thumbnail` apenas quando houver URL autorizada. Isso mantém seleção explícita/fallback e estado de arquivo frio já usados no catálogo, sem consultas adicionais do frontend por galeria. As consultas adicionais são limitadas pelas cinco galerias existentes; o resumo não acessa disco.
2. Estender a rota administrativa de prévia com `size=thumbnail|preview`, padrão `preview`. Em miniatura, selecionar derivados prontos do mesmo tenant, preferir `thumbnail` e tentar `admin_preview` somente se faltar arquivo válido. Manter a autorização/estado de mídia antes da resolução, caminho seguro, auditoria e resposta privada existentes. Não criar nova rota, variante ou transformação síncrona. O fallback preserva capas legadas e capas retidas de pasta fria.
3. Usar `next/image` com `unoptimized`, URL `/api` de mesma origem e carregamento lazy/decodificação async, como nos cards existentes, preservando cookies sem proxy de otimização de imagem. Reservar a área atual do card e usar `object-fit: contain` para preservar a fotografia inteira. Estado de carregamento/erro é local a cada capa e reinicia quando sua URL muda.
4. O resumo continua separado de storage e carteira. O hotfix nasce da produção verificada; a carteira finita/restore e demais entregas da main não serão incorporados. Registrar o compartilhamento de `backend/app/main.py` e `frontend/app/admin/page.tsx` para integração explícita futura.

## Risks / Trade-offs

- Miniatura legada ausente → fallback pode transferir a prévia maior; não promete latência real ou tamanho absoluto sem medição. Normalmente usa o derivado de 480 px existente.
- Arquivo desaparece após o resumo → erro restrito ao card; sem retentativa contínua ou imagem quebrada.
- Cache privado `no-store` → preservado para segurança; otimização de cache requer escopo próprio.
- Caminhos/banco de outro tenant → filtros e autorização existentes, cobertos por testes sintéticos.

## Migration Plan

Sem migration. Campo aditivo e parâmetro opcional preservam clientes antigos. Validar localmente com fixtures sintéticas; revisão humana precede sincronização/arquivo. Merge e publicação dependem de autorização específica e inventário operacional atualizado; rollback é de código, sem alteração de fotos ou dados.

## Publicação independente — decisão do proprietário

O empacotamento usa fonte produto `8a65f1a1561aa106f2f6adc5e6b899dd76cf579c`, árvore `a7970b9dd20b64236fc3786974b0a5a06952af10`, fixada separadamente da revisão de suporte. A CI inicial `47689475444` provou esse head na composição do PR, e os testes locais provaram a base isolada. O job nativo ARM64 reaproveita o contrato de bundle API/web, a base do bundle publicado `d59ad966` (hash `c868f9cccd9773f97431910afbd96d994695772dd5da717aba42ac4acadb890d`) e a imagem API ativa; copia somente o código backend da fonte e constrói a web com seu lockfile. Verifica SHA/árvore/CI de origem, labels, plataforma e blobs do código nas imagens, então produz artifact imutável sem credenciais nem acesso de produção.

Preparação usa branch/worktree própria `codex/prepare-overview-covers-app-bundle`, sem mudar o produto da main ou o trabalho da carteira. Esse job não publica nem instala perfil. O canal 0134 da carteira pode fornecer primitivas de troca/journal/recuperação, mas está fixado em origem, alvo e perfil próprios; seu reuso para o hotfix requer perfil explicitamente especificado e validado, não substituição improvisada de constantes em produção.

Para a publicação posterior da carteira, aceitar fonte descendente de `c20d1b32` e regressões das capas na composição final (backend e frontend). Verificar os blobs/rotas dentro das imagens, não apenas ancestralidade do suporte ou labels. O pacote `41844a14` e o fingerprint antigo ficam NO-GO; origem, base API, inventário de peers, digests e fingerprint deverão ser refeitos após o hotfix. O chat de origem registrou essa ordem em seu plano operacional, preservando os recibos antigos sem reutilizá-los como autorização.
