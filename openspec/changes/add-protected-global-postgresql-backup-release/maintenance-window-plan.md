# Plano da manutenção B1 — preparação, sem operação autorizada

## Estado comprovado em 02/12/2026

A preparação em memória não instalou arquivos nem alterou serviços. O Nginx Markina tem três binds somente leitura, e a configuração histórica não pode ser sobrescrita. O par proposto preserva o documento original e muda exclusivamente a origem de `/etc/nginx/nginx.conf`.

- Container: `6056df0d352f848b194d717d64be98263173d56973503198da47115267190170`.
- Imagem: `sha256:96868d9fa38f469a86d2f25787e43ee9ad330339d30be260aa9f5a338bb03751`.
- Binding integral: `67964eeb53de581c1e6bd0e03aea6bafefd48a6f5b95830f4a8d45549245e05c`.
- Modelo original privado: `/var/lib/markina-gallery/deploy-state/nginx-provenance/c0ce1e618fc50e074743f7c628d5e9688def3616727523e482d40e4156e9e777/candidate.compose.json`.
- SHA256 dos bytes desse modelo: `da1f66c44dbdfc3b5ab66ec52674a1afa01f96f35cae4f18228fee7a6d781dbd`.
- Modelo original resolvido: `11db942f03a8a15ebf00c1ac221a5b7df4b2bad692041cc670a33ce5950a93c0`.
- Configuração candidata: `da38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992`, 3244 bytes.
- Modelo candidato privado, digest canônico: `cf640c21e7f65779d52310641e11b30d3402744ac58a4593d254507ae092a605`.
- Modelo candidato resolvido: `6cd2d304bdce6846f7d3f970b4bc10f47c6a2c8b6247d794a6c9e18174216154`.

Os hashes de modelos canônicos usam `bridge.digest`; o hash do arquivo original usa os bytes efetivos. Não confundir as duas representações. A assinatura HMAC/manifesto de provenance existente foi conferida somente em memória; chave e configuração não foram emitidas. Todas as identidades/configurações dos containers permaneceram iguais antes/depois da preparação.

## Escopo proposto e impacto

Somente o container Nginx do projeto `markina-gallery`. Preservar imagem, nome, ambiente, políticas, redes externas já existentes, porta `127.0.0.1:8080 -> 80/tcp`, `mime.types`, `default.conf` e suas origens. O hostname público permanece `markina.pickyourpic.com.br`. Nenhuma alteração de DNS, TLS, Nginx Proxy Manager, rede, porta ou recurso de outro projeto.

A troca e a reversão exigem recriar o Nginx Markina; haverá breve indisponibilidade HTTP durante cada recriação. Após a troca, as rotas de aplicação retornam503 enquanto a manutenção estiver ativa. Não prometer tempo zero de indisponibilidade ou duração garantida sem ensaio. Esta janela de proxy não autoriza parar writers, executar migration, converter carteira, publicar aplicação ou ativar scheduler.

## Gates antes de qualquer aplicação

1. Implementação operacional e regressões proporcionais concluídas; CI verde no SHA exato integrado e bundle/paths B1 reconciliados. O preparador puro atual não é executor de manutenção.
2. Inventário imediatamente atualizado, proxy/modelo/arquivos/redes e versão Compose iguais ao plano aprovado, sem writer/cliente desconhecido. Drift invalida o plano.
3. Plano de janela e impacto aceito pelo proprietário, com autorização operacional explícita para o SHA/fingerprint. A autorização de código/CI não cobre recriação remota.
4. Sob lock comum do release, instalar arquivos privados imutáveis em raiz própria `/var/lib/markina-gallery/b1-maintenance` com ancestrais root e sem alterar `deploy-state` ou suas permissões. Preservar par original/candidato e recibo; conferir ownership, ausência de links, hashes e configuração real montada.
5. Provar sintaxe da candidata em ambiente isolado compatível antes da troca. Não reutilizar o operador0090, Compose genérico nem o comando API/web de reload como instalador de manutenção.

## Aplicação implementada localmente — ainda não executada no servidor

- Revalidar o proxy e todos os peers, mantendo o lock comum e registrando estado anterior.
- Parar somente o Nginx comprovado de forma graciosa com SIGQUIT e sem fallback SIGKILL. O mecanismo histórico `docker stop --timeout -1` é candidato de reutilização; timeout/retorno incerto interrompe o fluxo, sem repetir nem remover container em execução.
- Somente após provar saída normal, sem OOM/restart, recriar exclusivamente `nginx` com o modelo privado candidato, sem dependências, pull ou build. Não usar `compose down` nem remover volumes/redes/imagens.
- Provar imagem/configuração/binds/redes/porta e hashes, sintaxe, saúde `/healthz` e503 nas rotas de aplicação via HTTPS público e acesso local aprovado. Conferir `/api/health` enquanto a API ainda estiver ativa; ela pode ficar indisponível durante a drenagem posterior e não é evidência isolada de manutenção.
- Registrar novos IDs/fingerprint em recibo próprio B1, sem reescrever os manifests de provenance/bridge históricos. A prova de manutenção não autoriza migration por si só.

## Reversão proposta

Usar o modelo original privado comprovado, com os arquivos originais intactos. Revalidar a identidade da candidata instalada antes de pará-la; nunca selecionar container só pelo nome. Aplicar a mesma parada graciosa e recriação restrita, conferir bytes/binds/imagem/configuração e respostas200 esperadas. Em caso de falha ou estado incerto, preservar evidências e manter o tráfego bloqueado quando possível; não repetir comandos cegamente nem reiniciar writers para contornar o gate. Depois de migrations, eventual liberação de tráfego depende da compatibilidade e recuperação do B1 completo, não apenas do proxy.

## Limites atuais

Biblioteca `global_postgresql_maintenance_executor.py` implementa instalação privada, journal, lock comum efetivamente adquirido, teste de sintaxe isolado e aplicação/reversão por comandos restritos. Testes POSIX reais para arquivos/lock; roundtrip com Docker/HTTP sintéticos; teste de sintaxe Nginx real local com fontes sintéticas, network none/rootfs RO e somente capability CHOWN para validar os diretórios de cache, sem portas e sem pull. O container de teste encerrado é removido por ID/label comprovados e sua ausência conferida; timeout não autoriza matar o teste.

Nenhuma instalação, parada, recriação, reload, HTTP503 ativo, migration ou publicação foi realizada no servidor. A biblioteca exige callback confiável de autorização do caller para operação/SHA/fingerprint; não fornece CLI nem autentica CI/aprovação humana por JSON. Falta wrapper protegido e ligação com a drenagem/publicação. A reversão atual exige peers iguais ao inventário da instalação; eventual substituição intencional de API/web/workers pelo B1 exigirá inventário aprovado atualizado e contrato explícito antes da reabertura, sem afrouxar o guard de peers por inferência. Tasks16.4/17.3/6.4 permanecem abertas.
