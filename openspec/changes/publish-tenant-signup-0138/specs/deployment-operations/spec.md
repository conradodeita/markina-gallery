# Spec Delta

## ADDED Requirements

### Requirement: Publicação protegida do controle de cadastro 0138

A publicação SHALL vincular SHA integrado, CI aprovada, inventário, revisão inicial 0137, migração aditiva 0138 e artefatos exatos aprovados. O cadastro público MUST estar fechado durante e após a publicação. O executor SHALL registrar a fase e preservar dados e serviços fora do escopo.

#### Scenario: Schema, imagem ou autorização divergente

- **WHEN** o estado observado diverge do inventário aprovado ou falta evidência ou autorização exigida
- **THEN** o executor recusa a operação antes da transição e registra o impedimento sem expor segredos

#### Scenario: Falha após a expansão

- **WHEN** o banco já está na 0138 e a aplicação nova falha no aceite
- **THEN** a recuperação mantém o schema expandido e só restaura um runtime anterior com compatibilidade comprovada

### Requirement: Vínculo protegido do endereço público legado do proprietário

A operação SHALL associar somente o endereço atual da instalação ao tenant ativo do proprietário persistido. A mudança SHALL confirmar o endereço, a identidade do tenant e a resolução anterior, e gravar o vínculo e a auditoria juntos. DNS, TLS, origem pública e URLs de clientes SHALL ser preservados.

#### Scenario: Conta legada ativa com endereço disponível

- **WHEN** o endereço autorizado pertence ao mesmo tenant que o fallback atual resolve e estão presentes a aprovação e o inventário vigentes
- **THEN** a operação usa vínculo explícito pronto e confirma o mesmo destino público após o commit

#### Scenario: Repetição ou conflito

- **WHEN** o mesmo vínculo já está gravado e verificado, ou o endereço, o tenant ou a resolução mudaram desde o inventário
- **THEN** a mesma operação confirmada é idempotente e a divergência é recusada sem nova escrita
