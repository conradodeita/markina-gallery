## Context

CI da main 47832345301 verde no produto efa76b94. Web imagem 94fb09fb7ded, API 9d3fc8d00c37 e proxy 96868d9fa38f saudáveis no inventário anterior. Proprietário autorizou preparar e publicar nesta janela.

## Decisions

Fixar ancestry, versão e hash da migração antes de tocar o banco. Executar só a expansão PostgreSQL numa transação com lock e limites, e provar a versão antes do commit. Reusar lock de publicação, provas de identidade, modelagem e troca por ID. Fixar artifacts ARM64, prova de recuperação, snapshot dos peers e aprovação do environment ao inventário atual. Reter contêineres anteriores. Em recuperação, retornar API/web anteriores e manter a coluna nullable. Não alterar executores históricos nem usar a rota web-only para a migração.

O verificador dos dois arquivos reutiliza a inspeção de tar sem extração feita pelo canal de web. A validação desse canal conserva a mesma função de entrada e o mesmo papel permitido. O novo manifesto fixa API e web separadamente e recusa troca de papéis, tags que não sejam as desta janela e conteúdo divergente.

O inventário inicial confere somente nomes operacionais exatos, bindings e início dos contêineres, saúde, schema por consulta de metadados somente leitura e composição das duas imagens preparadas. O inventário público divulga o hash dos demais contêineres, sem configuração privada. Esse inventário técnico ainda precisa ser vinculado à evidência de recuperação e à aprovação da janela antes de habilitar a mutação.

O inventário final vincula a configuração privada de backup, o worker de backup em uso e o inventário técnico. O executor gera e verifica uma cópia lógica consistente pelo mecanismo global existente imediatamente antes da expansão, com schema 0134, sem retenção ou limpeza de snapshots. O único processo de migração recebe a URL do banco por stdin, limitada ao namespace do contêiner PostgreSQL aprovado. Backup e migração executam em contêineres descartáveis, sem portas, com filesystem somente leitura e limites de recursos. Identidades e intenções são registradas antes dos efeitos. Recuperação exige inventário e revisão próprios, não reduz o schema, não restaura dados, e recusa estados de identidade incerta.
