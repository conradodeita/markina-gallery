# Verificação e handoff

## Caminho preparado

1. Na main revisada, com CI completo verde, disparar manualmente a preparação. Ela produz imagens ARM64 de API, frontend, worker e migrate, o Nginx versionado e o SQL offline da expansão 0139. Preparações de PR exercitam o mesmo build, mas não podem entrar na aprovação.
2. Antes de pedir aprovação, fazer inventário protegido atual. Registrar SHA e imagens ativas, arquitetura, schema real, portas e subdomínio da galeria, montagem e hash do proxy efetivo, isolamento dos serviços, janelas e plano de reversão. Para o operador futuro, persistir o inventário em um formato verificável e vinculá-lo ao pacote, com confirmação do caminho de promoção no host e da compatibilidade do binário de volta com o schema expandido.
3. Informar a execução da preparação na main, o fingerprint do manifesto e o fingerprint do inventário revisado no workflow de aprovação. O ambiente `production` exige revisores. Conferir a revisão aprovada e a autorização da janela separadamente antes de escrever no host.
4. O recibo `package_approved` identifica pacote, SHA e inventário declarado. Ele não atesta saúde remota nem vincula sozinho um inventário a um destino real. O operador futuro deve ler novamente o inventário autorizado, verificar a igualdade dos hashes e recusar deriva, recibo de outro run ou diferença na arquitetura/schema, antes de qualquer mudança.
5. Para executar a publicação futuramente, congelar apenas os writers necessários do projeto, aplicar a expansão explícita com a imagem migrate, verificar o head e a preservação dos dados e promover API e worker juntos, seguidos por web e Nginx. Conferir proxy montado, identidade de imagens, rotas, saúde e logs e só então habilitar a galeria autorizada. A reversão usa imagens anteriores apenas depois de comprovar compatibilidade com o schema expandido.

## Verificação local

Os testes de pacote e política passaram (10 testes incluindo a política do CI). Ruff, actionlint, OpenSpec estrito, Nginx em contêiner isolado e a geração offline do SQL 0138 → 0139 também passaram. A preparação integrada no runner ARM64 e o recibo protegido ainda não foram executados. O fluxo não acessa SSH, registro de produção nem PostgreSQL remoto.

## Limite da entrega

O coletor de promoção e seu workflow seguem no PR #599. Cinco testes sintéticos cobrem sanitização, recusa de rota, montagem ou revisão divergentes e a política de execução manual protegida. Ruff, Actionlint e OpenSpec estrito passaram. O coletor usa como hipótese os nomes do último release revisado, e a análise dos arquivos de configuração precisa ser confrontada com o runtime efetivo. O workflow manual exige main, CI verde e aprovação no ambiente `production`, e salva relatório sanitizado como artefato privado. Não houve execução remota nem confirmação de schema, aliases ou montagens reais nesta etapa.

O operador de promoção remota ainda precisa de desenho vinculado ao inventário efetivo e revisão independente. Os operadores históricos têm escopos fixos e não recebem uma exceção para 0139. A aprovação comprova revisão do pacote, sem autorização implícita para aplicar migration, trocar rotas ou ativar o piloto.
