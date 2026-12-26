## 1. Transição interna

- [x] 1.1 Implementar e validar migração, leitura posterior e reversão dos dois bindings.
- [ ] 1.2 Integrar ao publicador protegido, provar a composição com a troca pública e revisar o plano antes da autorização operacional.

Sete testes direcionados verificaram escopo, preservação de configuração, leitura após escrita, reversão em ordem inversa e proteção contra deriva externa. A integração ao supervisor continua aberta.

## 2. Proxy operacional

- [x] 2.1 Construir o bundle versionado e validar o escopo exato das alterações.
- [x] 2.2 Ensaiar a troca e a reversão com dois proxies e a fronteira de ingresso sintética.

O bundle foi gerado a partir dos três arquivos revisados. O ensaio com dois proxies e um edge sintético confirmou Markina, wildcard autorizado, recusa de hostname inválido, bloqueio das rotas privadas e reversão. Uma requisição em andamento terminou no proxy original e o host de controle permaneceu estável. A integração dos efeitos reais ao publicador segue aberta na task 1.2.

## 3. Preparação dos contêineres candidatos

- [x] 3.1 Projetar as definições de API e proxy a partir do runtime revisado, sem publicar portas nem anunciar aliases ativos.
- [ ] 3.2 Conectar a preparação dos contêineres ao publicador protegido e validar o handshake no ambiente autorizado.

A projeção somente leitura sobre o estado do Oracle preservou os binds da API, mudou as três URLs esperadas e não atribuiu portas aos candidatos. Sete testes verificaram os modelos da API e do proxy, a ordem da preparação e as recusas por deriva ou exposição indevida. A integração operacional do journal e do guard com o publicador permanece pendente.

O adaptador de staging reutiliza o lock, journal, criação protegida do Docker e verificação de aprovação. Antes de qualquer criação, o workflow exige a revisão humana do ambiente, confere a CI no SHA de suporte, o fingerprint do inventário e os hashes do edge. Depois da criação, compara a identidade e a saúde dos candidatos e exige que o fingerprint dos serviços ativos permaneça igual. O diagnostico de deriva foi testado em Linux sem criar recursos. A execução protegida 51828021011 confirmou os dois candidatos no Oracle sem troca de tráfego. O leitor do recibo confere a sequência do journal, os IDs e a saúde atual dos candidatos. A integração desse leitor ao supervisor de corte continua na task 1.2.

## 4. Persistência do roteamento do edge

- [x] 4.1 Validar a atualização reversível do host Markina pelo contrato do NPM 2.15.1, preservando os demais campos.
- [ ] 4.2 Conectar o acesso administrativo autorizado, o arquivo wildcard e a aprovação ao supervisor de publicação.

Seis testes verificaram a atualização exclusiva de forward_host, a leitura posterior, reversão em resposta ambígua, recusa de deriva ou domínio alheio e coordenação com o arquivo wildcard. O token administrativo deverá ser entregue por meio protegido quando o publicador for integrado. Nenhuma chamada autenticada foi feita ao NPM de produção.

A composição do publicador confere o recibo antes de registrar efeitos, prepara o edge antes de migrar os webhooks e revalida a saúde dos IDs registrados durante o corte. O teste integrado com o contrato do NPM e o Evolution simulado verificou a publicação e a restauração dos dois destinos públicos e dos dois webhooks após falha de saúde. A ligação executável ao Oracle, a credencial do NPM e a validação operacional continuam pendentes.

O adaptador do edge vincula as operações ao ID, à imagem e ao bind /data observados no Oracle. Dois testes verificaram a recusa por deriva e o escopo dos comandos e da escrita. A chamada desse adaptador pelo executor autorizado e a verificação HTTPS do corte ficam pendentes.

O adaptador do executor liga o lock do Oracle a uma nova leitura do inventário, ao journal e às verificações públicas antes de considerar o corte validado. A entrada protegida que valida a aprovação de publicação, o transporte Evolution na rede da API e a prova do hostname wildcard ainda precisam ser ligados antes de habilitar o workflow de corte.

O executor usa a sonda HTTPS do tenant sintético suspenso para verificar a negativa do wildcard após troca ou reversão. A leitura pública confirmou HTTP 403 com TLS válido antes da troca. Essa sonda SHALL continuar recusando o hostname suspenso e não substitui o aceite de um hostname autorizado.

A autorização de publicação é vinculada ao workflow de corte, ao fingerprint e à aprovação do proprietário no ambiente production. Uma aprovação da preparação não habilita publicação. O workflow de corte permanece pendente até a ligação do transporte privado e das sondas operacionais.

O executor monta o transporte Evolution com o blob revisado e o ID da API candidata do recibo. As leituras e escritas usam a rede privada da candidata, com revalidação do lock e dos contêineres antes da chamada. O JSON segue pela entrada padrão, e o teste verifica que o segredo não aparece nos argumentos do processo. O bootstrap ainda precisa fornecer o blob e os valores esperados de autenticação pelo caminho protegido.

Os valores esperados dos dois webhooks são conferidos em memória a partir das configurações da API original e candidata, ambas identificadas pelo recibo. O bootstrap não precisa receber esses segredos do GitHub. Valores ausentes, iguais entre canais ou divergentes entre instâncias recusam o corte.

O workflow manual de publicação usa o ambiente production e vincula o hostname autorizado ao título verificado da execução, junto do fingerprint. O carregador confere o SHA atual da main e encaminha somente o módulo Evolution do Git para o executor. O executor exige HTTP 200 no hostname autorizado antes de iniciar efeitos, na validação final e na reversão. O token NPM_CUTOVER_TOKEN é fornecido exclusivamente pelo segredo do ambiente. A execução operacional requer um hostname ativo autorizado e revisão do workflow.

A execução 51934445982 foi recusada. A comparação do candidato com a main demonstrou uma divergência só no teste backend/tests/test_photographer_signup.py. O validador somente leitura aceita exclusivamente essa diferença conhecida. A preparação e a publicação mantêm a comparação estrita. O recibo de recusa agora identifica a fase sem registrar credenciais ou detalhes internos.
