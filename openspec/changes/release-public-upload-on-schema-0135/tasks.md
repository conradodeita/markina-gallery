## 1. Preparação e publicação

- [x] 1.1 Gerar o pacote de sobreposição do indexador com hashes das fontes e validar sua geração determinística.
- [ ] 1.2 Vincular os três candidatos ao inventário, CI principal e revisão protegida. Validar em modo local as recusas e recuperação.
- [ ] 1.3 Publicar indexador, API e web e verificar saúde e schema. Iniciar o lote autorizado somente após a prova publicada.

## Evidência

O gerador local produziu duas vezes o mesmo manifesto e apenas os três módulos previstos. Passaram o teste focado do pacote, Ruff e os dois ensaios pré-existentes de MPO sobre as fontes reconstruídas. A validação em imagem ARM64 e a autorização do corte seguem como parte da etapa 1.2.

O executor, com revisão protegida, inventário, journal e recuperação, foi preparado. Dez testes em contêiner ARM64 com emulação passaram para ordem, recusa do corte, recuperação após admissão MPO e integridade do candidato. O pacote foi verificado separadamente. A etapa 1.2 aguarda o CI e a verificação do candidato e inventário reais no host.

A execução de stage 47983911740 foi recusada no bootstrap antes da leitura do pacote. A prova somente leitura no host identificou a ausência de global_postgresql_publication_caller na allowlist. A importação completa passou no Python 3.10 do Oracle com a entrada adicionada, sem iniciar o executor.

O stage 48007013004 parou antes da transmissão dos artefatos. A consulta somente leitura reproduziu sha_nao_e_main_atual ao verificar o commit de produto pelo gate de ponta da main. A prova passa ao verificar o CI de push/main daquele ancestral e os jobs obrigatórios, mantendo a checagem da ponta da main para o executor e a igualdade do código de produto entre as revisões.
