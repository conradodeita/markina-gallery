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
