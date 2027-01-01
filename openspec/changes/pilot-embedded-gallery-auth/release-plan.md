# Plano de publicação do piloto

## Candidato

Branch `codex/pilot-embedded-gallery-auth` reconciliada com a `main` em `fe29ef68` por fast-forward, sem conflito com os arquivos da mudança. A revisão anterior da cadeia continua `20261213_0138`. O candidato mantém a incorporação desativada por padrão. Este plano cobre preparação e CI na branch. A publicação, o acesso ao ambiente produtivo e a ativação por galeria exigem autorização operacional separada.

## Escopo e estratégia

O verificador `scripts/check_prod_app_release_scope.py` aprova blobs explícitos de API/web. Os novos módulos, a alteração no worker, a configuração do Nginx e a migração deste piloto precisam de um escopo de release revisado. O pipeline de publicação do subdomínio automático é precedente para inventariar API, web, worker e proxy. Os fluxos protegidos 0138 e de proveniência do Nginx são precedentes para schema e proxy. Eles têm escopos próprios e não autorizam reaproveitamento direto para este candidato.

1. Preparar um release protegido específico ou estender de forma revisada a cobertura de publicação. Vincular o SHA exato aprovado aos digests de API/web/worker, ao hash e à proveniência do Nginx e às revisões de banco esperada e alvo. Cobrir a nova fronteira no teste de escopo. Não ampliar o verificador com curingas para contornar a aprovação.
2. Antes de solicitar autorização de publicação, inventariar versões ativas de API, web, worker e Nginx, head do banco, origem canônica, portas/subdomínios e artefatos de recuperação. Inspecionar o proxy efetivo e a origem usada pelo frontend para consultar metadata. Apresentar impacto e reversão da troca de cada componente, inclusive dependências compartilhadas. Produzir evidência local/CI de compatibilidade do schema expandido com o runtime anterior.
3. Na operação autorizada, expandir o banco com a revisão `20261230_0139` antes de iniciar qualquer processo candidato que mapeie as novas colunas. Confirmar o head e a disponibilidade dos dados legados. O novo código pressupõe a presença dessas colunas, mesmo com o piloto desligado.
4. Publicar API e worker com o mesmo código aprovado antes da web, preservando o roteamento atual. O worker novo invalida a entrega OTP pendente se a incorporação for revogada. Aplicar ao proxy somente a configuração aprovada do projeto, com teste sintático e verificação efetiva de CSP, Host e ausência do endereço incorporado nos logs antes de habilitar. Confirmar as imagens efetivamente usadas e a saúde de todos os serviços.
5. Ativar somente a galeria, conta e origem do fotógrafo autorizadas. Validar OTP real, fallback, troca de conta, aplicativos instalados e republicação no site aprovado, respeitando as evidências ainda pendentes do piloto.

## Reversão

Desativar a incorporação, remover o trecho externo e confirmar que o link direto vigente continua funcionando. Se for necessário reverter o runtime, restaurar as versões aprovadas anteriores de API, web, worker e proxy, com o schema aditivo preservado após comprovar compatibilidade. Qualquer downgrade de banco exige decisão e autorização separadas.

## Gate de produto

A confirmação de substituição do link no painel continua em aberto. O painel exibe aviso antecipado permanente e ação de copiar o trecho atualizado. O procedimento de incidente que substitui o link segue fora do editor cotidiano. Manter essa diferença explícita na revisão, sem introduzir controle cotidiano de rotação no release.
