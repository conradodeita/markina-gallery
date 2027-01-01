# Validation

Passaram 40 testes locais. As fixtures verificam cobertura da configuração e das camadas por digest, conteúdo removido em camada posterior, recusa de cobertura parcial e de deriva, e proteção dos campos do relatório. Ruff, sintaxe YAML e Bash, política do release protegido e OpenSpec estrito passaram. O coletor reaproveita o inventário e a chave SSH protegida existentes. Não houve alteração de credenciais nem execução no host.

A etapa 2.1 permanece pendente. O ambiente production aceita somente a main. Após revisão e integração autorizadas, é preciso CI da main verde e um inventário protegido vigente no novo SHA para disparar o workflow manual. O relatório de padrões é triagem, sem autorização de uso ou transferência das imagens e sem atestação independente. A revisão efetiva deve cruzar os metadados de origem com o release comprovado.
