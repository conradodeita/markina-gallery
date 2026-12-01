## 1. Prova integrada em desenvolvimento

- [x] 1.1 Provar cópia PostgreSQL cifrada, leitura de retorno e restauração em banco isolado. Registrar versão, duração e recuperação com chave externa.
- [x] 1.2 Provar extração de um fotógrafo a partir da cópia global restaurada, com dois fotógrafos distintos e verificação de relações e ausência de dados cruzados.
- [x] 1.3 Exercitar upload e solicitação de recuperação de uma pasta fria pelo aplicativo com dois fotógrafos sintéticos e o mesmo conjunto de ferramentas da cópia global. Verificar catálogo/isolamento, readback integral, exclusão por objeto e falha sem débito; preservar UI/fila existentes.
- [x] 1.4 Validar prazo de elegibilidade de 30 dias, 30 dias fixos após nova recuperação do fotógrafo conforme `fix-cold-recovery-access-window`, taxa configurável por pasta/ciclo, reserva idempotente, débito só após disponibilização íntegra, liberação em falha, reserva em reconciliação incerta, proprietário com carteira finita/concessão própria conforme decisão posterior use-finite-owner-credits e ausência de expurgo automático.
- [x] 1.5 Registrar resultado único da prova, compatibilidade operacional dos mesmos componentes com restauração global e seletiva, retenção/exclusão por objeto, duração e escopo de implementação conjunta.

## 2. Implementação local agrupada — marco 1

- [x] 2.1 Integrar a frente finita do proprietário e o adapter/bindings Rclone preservados, reconciliar schema/ownership e manter isolamento/legado sem conversão real.
- [x] 2.2 Executar as validações afetadas na candidata, corrigir incompatibilidades de composição e deixar o fluxo local pronto para o ensaio único do marco 2.

Plano e limites em local-integration-plan.md; gates operacionais separados no marco 3.

Evidência verificável dos itens locais: local-integrated-validation.md e scripts/prove_integrated_backup_media.py, exit 0 em 86,2 s (PostgreSQL/Restic/Rclone reais, dois Tenants sintéticos, HTTP autenticado, reserva/falha/retry/débito, roundtrip misto de catálogo e isolamento). Os checkboxes encerram o escopo sintético; não significam custódia externa, ativação, conversão real ou release operacional. Revisão/CI da candidata conjunta permanecem requisitos de integração.
