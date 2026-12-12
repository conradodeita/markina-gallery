# Tasks

## 1. Contrato do publicador

- [x] 1.1 Após revisão da proposta, implementar e validar o perfil delimitado à revisão 0137, com identidade de origem e candidatos, recusa de alterações fora do delta e journal próprio. Validação em testes de contrato e carregamento.
- [x] 1.2 Validar ordem da troca, recusas, repetição e recuperação nas duas fases, incluindo recusa de API incompatível após gravar ícones novos. Transições em testes de efeitos simulados e SQL de compatibilidade em PostgreSQL 17.11 sintético.

## 2. Prova integrada

- [ ] 2.1 Provar em ambiente ARM64 isolado sobre PostgreSQL 0137 sintético o cadastro e a edição do proprietário, recusa a outras contas, catálogo do tenant, preparação da compra e preservação do snapshot. Usar os binários vinculados ao manifesto e simular pagamentos externos.
- [ ] 2.2 Ensaiar recuperação antes e depois de gravar os novos ícones, verificar leitura e edição após recuperação compatível e revisar diff, escopo, testes e CI.

## 3. Publicação protegida

- [ ] 3.1 Registrar inventário atualizado, portas e domínio, manifesto, impacto medido e plano de recuperação para aprovação específica.
- [ ] 3.2 Após aprovação, acompanhar a publicação e verificar independentemente schema, serviços, HTTPS, identidade de imagens e a saúde da área de créditos.
