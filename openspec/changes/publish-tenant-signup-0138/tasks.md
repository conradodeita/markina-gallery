# Tasks

## 1. Inventário e revisão

- [x] 1.1 Confirmar o estado do PR #553, CI do SHA e os limites dos publicadores existentes. PR em revisão com os checks obrigatórios aprovados no SHA `2a54f1b6`. O portal ainda responde fechado e os publicadores históricos recusam um novo delta.
- [x] 1.2 Confirmar o contrato de roteamento local. Em SQLite em memória, o host do proprietário resolveu na conta única e perdeu a resolução com um segundo tenant. Com vínculo explícito `ready`, o mesmo host e links públicos sintéticos continuaram no proprietário, o segundo tenant resolveu no próprio host e um hostname desconhecido não resolveu. Esta prova usa os resolvedores reais e não executa o futuro operador protegido.
- [x] 1.3 Obter revisão e aceite dos artefatos antes de implementar o novo perfil. Aceite expresso em 13/12/2026. O PR #553 foi integrado no SHA 4bb78032e04232f29687b976841d4d5c2b8f3c67.

## 2. Preparação local

- [x] 2.1 Implementar o perfil de publicação usando as primitivas protegidas existentes e um escopo exato. Provar recusa com SHA, revisão, artefato, fingerprint ou autorização divergentes. Aprovar em banco isolado a sequência 0137 → 0138, cadastro fechado, saúde e recuperação para binários compatíveis. Perfil e provas locais implementados. As nove imagens ARM64 exatas passaram no ensaio isolado descrito em validation.md. O contrato da prova foi registrado em compatibility.json.
- [x] 2.2 Implementar o vínculo autorizado do hostname legado. Provar operação atômica, idempotência, recusa de endereço e tenant divergentes, ausência de efeitos parciais em falha de auditoria e preservação dos links com mais de um tenant.
- [ ] 2.3 Registrar o inventário e plano de impacto estritamente limitados ao projeto após CI do SHA integrado. Documentar o campo de reversão, imagens anteriores e resultados dos ensaios que continuam válidos. Evitar reconstrução de ensaios históricos de crédito, biometria e backup. Há inventário preliminar read-only em validation.md. O fingerprint protegido exige SHA integrado e a execução própria do novo perfil.

## 3. Execução autorizada

- [ ] 3.1 Com a autorização de publicação e fingerprint vigentes, expandir para 0138 e publicar API/web com cadastro fechado. Verificar runtime e schema, saúde, rotas existentes e estado do proprietário. Exigir confirmação de saúde e preservar rollback compatível.
- [ ] 3.2 Com aprovação específica para vincular o hostname, executar e verificar o destino e a auditoria. Confirmar o acesso pré-existente e registrar a evidência sanitizada.
- [ ] 3.3 Entregar os recibos à change de cadastro. Configuração de canais, gates de backup e recuperação, prova sintética em produção e abertura pública dependem das etapas e aprovações vigentes. Sincronizar e arquivar somente após o aceite humano.
