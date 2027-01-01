# Validation

Passaram 40 testes locais. As fixtures verificam cobertura da configuração e das camadas por digest, conteúdo removido em camada posterior, recusa de cobertura parcial e de deriva, e proteção dos campos do relatório. Ruff, sintaxe YAML e Bash, política do release protegido e OpenSpec estrito passaram. O coletor reaproveita o inventário e a chave SSH protegida existentes. Não houve alteração de credenciais nem execução no host.

A etapa 2.1 permanece pendente. O ambiente production aceita somente a main. Após revisão e integração autorizadas, é preciso CI da main verde e um inventário protegido vigente no novo SHA para disparar o workflow manual. O relatório de padrões é triagem, sem autorização de uso ou transferência das imagens e sem atestação independente. A revisão efetiva deve cruzar os metadados de origem com o release comprovado.

## Revisão do acesso ao armazenamento

O exportador clássico do Docker pode materializar o arquivo em um diretório temporário do daemon. O coletor passou a abrir somente arquivos existentes de armazenamento clássico overlay2, com proteção contra links simbólicos e caminhos fora da camada. Cada camada recomposta pelo tar-split é comparada com seu DiffID. Não existe fallback por exportação. [Exportador do Docker Engine](https://raw.githubusercontent.com/moby/moby/v28.5.2/image/tarexport/save.go)

A árvore de configuração do Docker pode estar restrita a root. Se a conta atual não puder abrir esses arquivos, a execução protegida deve falhar com acesso negado, sem recorrer a sudo, alterar ACL ou permissões, habilitar outro backend ou recriar containers. A revisão com a identidade e o armazenamento reais continua pendente. [Implementação do armazenamento de configuração](https://raw.githubusercontent.com/moby/moby/v28.5.2/image/fs.go)

Passaram 42 testes locais nesta revisão. Um teste de abertura relativa e recusa de symlink foi omitido no Windows e será executado no runner Linux do CI. Ruff, OpenSpec estrito e a política de release protegido passaram.
