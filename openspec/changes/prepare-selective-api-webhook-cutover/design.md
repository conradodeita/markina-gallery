## Context

A leitura de produção confirmou os dois canais habilitados, as mesmas opções dos ensaios sintéticos e o destino interno api. O Evolution retorna webhookByEvents e webhookBase64 na leitura e recebe byEvents e base64 na gravação.

## Decisions

O componente SHALL tratar somente LEGACY_A e PILOT_B. O destino SHALL passar do alias api ao alias interno api-31b8396d na mesma porta e rota. O componente recebe o transporte autenticado, a verificação do guard e o journal do publicador. Ele SHALL registrar intenção antes de escrever, preservar headers e eventos e exigir leitura posterior. O journal não recebe headers nem credenciais.

A API antiga SHALL permanecer acessível enquanto o publicador revisa a confirmação final. Uma falha depois de uma tentativa de escrita SHALL iniciar a reversão em ordem inversa. O componente só poderá reescrever um canal quando o estado observado corresponder ao original ou ao estado esperado da transição. Se houver divergência externa, o publicador SHALL preservar as duas APIs e pedir recuperação supervisionada.

Este componente não dispõe de entrada executável de produção. O fluxo final ainda exige transporte e journal operacionais, validação da candidata, troca pública, aprovação separada e ensaio da composição.

O supervisor SHALL iniciar a candidata em um alias exclusivo, manter a API anterior acessível e conferir sua identidade antes de cada efeito. Depois de validar a saúde da candidata, SHALL operar a migração dos webhooks e a mudança das duas rotas públicas como uma transação com reversão. O supervisor registra a intenção antes de recarregar o proxy, restaura o proxy se a verificação pública falhar e preserva ambas as APIs se o estado do proxy ou do provedor ficar incerto. O procedimento de retirada da API anterior permanece sujeito à confirmação das conexões e do estado observado.

### Evidência da composição no laboratório

O supervisor coordenou o Nginx com a transação simulada do Evolution. O ensaio usou os bytes da configuração ativa, confirmou a publicação e provocou uma falha para verificar a reversão do proxy e dos dois webhooks. O alvo original permaneceu disponível e o proxy continuou bloqueando a rota interna ao público. A escrita local em Linux preservou o inode e recusou deriva. Evidência operacional: publication-composition.json no acervo privado.

### Bloqueio de materialização no Oracle

O arquivo /etc/nginx/conf.d/default.conf do proxy está montado somente leitura a partir de docker/nginx/nginx.conf no checkout de produção. A leitura confirmou que o arquivo rastreado está limpo e que o arquivo de configuração principal depende do recibo de proveniência do proxy. Alterar a origem do bind diretamente deixaria o checkout divergente. A atualização do catálogo de publicação exige uma materialização operacional suportada do proxy e uma prova de reversão. Este PR mantém a execução em produção pendente.

### Materialização operacional do proxy

O proxy candidato SHALL usar um bundle privado imutável fora do checkout, com os três arquivos de configuração vinculados a hashes. O bundle SHALL preservar nginx.conf e mime.types e alterar somente os dois upstreams da API no default.conf. O candidato tem alias próprio, sem portas no host. O proxy antigo permanece disponível para reversão.

O roteamento do edge SHALL limitar a troca aos arquivos da Markina e do wildcard que foram inventariados. Alterações de origem, configuração ou domínio SHALL recusar o corte. A operação não altera certificados nem outros hosts do NPM. O ensaio SHALL verificar a troca e a reversão com a instância original em execução.

O modelo da API candidata SHALL preservar a configuração ativa e os volumes, alterar apenas as três URLs de webhook previstas e remover aliases do serviço ativo. O modelo do proxy SHALL montar exclusivamente os três arquivos versionados, no modo somente leitura. As duas instâncias SHALL ficar sem portas publicadas e sem os rótulos de serviço do Compose ativo. O publicador deverá vincular seus IDs ao journal e confirmar a identidade sob o mesmo lock do inventário.

O arquivo proxy_host/3.conf é gerado pelo Nginx Proxy Manager. A troca definitiva do host Markina SHALL atualizar exclusivamente forward_host pelo contrato administrativo do NPM, com leitura e reversão do mesmo host. A edição direta desse arquivo não é um mecanismo de publicação. A rota wildcard continua no arquivo customizado e SHALL ser tratada separadamente sob o mesmo guard. Nenhuma credencial administrativa do NPM deverá ser lida do banco ou incorporada ao repositório.

O corte SHALL reaproveitar o recibo final da preparação, vinculado aos IDs dos originais e dos candidatos. A validação SHALL usar o leitor seguro do journal e ocorrer sob o lock de produção. O caminho de primeira publicação SHALL recusar recibos incompletos ou journals com efeitos posteriores, que exigem reconciliação própria.

O executor no Oracle SHALL conferir o ID, a imagem e a montagem /data do NPM antes de atuar. A escrita direta SHALL alcançar exclusivamente custom/http_top.conf e conferir o conteúdo anterior no mesmo arquivo. O arquivo gerado do host Markina SHALL continuar sob gerenciamento do NPM.

A validação protegida usa workflow separado da publicação. Ela SHALL conferir a autorização de validação, o fingerprint do inventário, a leitura autenticada do host 3 do NPM e as respostas HTTPS de um hostname ativo autorizado e da sonda suspensa. A validação SHALL usar somente GET e SHALL preservar as rotas existentes.

A publicação SHALL usar sondas positivas e negativas com hostnames distintos. Durante a janela autorizada do tenant sintético, o endereço reativado SHALL responder HTTP 200 e o hostname de controle desconhecido SHALL responder HTTP 403. A suspensão posterior do tenant sintético SHALL ser confirmada por HTTP 403.

A revisão ARM64 15f4024c SHALL ser vinculada ao inventário pelas identidades locais das duas imagens verificadas. A preparação SHALL usar aliases distintos dos candidatos anteriores e materializar um novo bundle, preservando contêineres, recibos e configuração da preparação anterior.
