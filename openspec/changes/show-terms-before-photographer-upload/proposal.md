# Proposal

## Why

Fotógrafos podem concluir o perfil e comprar créditos, mas só descobrem que falta aceitar os Termos de uso depois de uma tentativa de upload bloqueada por 409. O aviso atual é genérico e leva a outra página, então o fotógrafo precisa sair do fluxo sem ver qual requisito falta nem o documento vigente.

## What Changes

- No bloqueio de onboarding originado no fluxo de upload, orientar especificamente sobre Termos de uso e abrir um diálogo acessível na própria tela.
- Buscar o texto integral e a versão vigentes na API autenticada; exigir checkbox afirmativo inicialmente desmarcado e usar o endpoint existente de aceite.
- Após aceite confirmado, informar que o usuário pode voltar ao upload e iniciá-lo manualmente. Nunca reenviar fotos automaticamente.
- Manter o upload bloqueado e explicar perfil incompleto, Termos indisponíveis, versão alterada ou falha de API, oferecendo Configurações.
- Preservar a compra de créditos sem aceite, conforme o contrato posterior vigente do onboarding.

## Capabilities

### New Capabilities

- Nenhuma.

### Modified Capabilities

- photographer-onboarding: apresentar e registrar o aceite vigente dos Termos dentro do fluxo bloqueado de upload.

## Impact

- Frontend: aviso global de gate do fotógrafo, utilitário do evento de onboarding e teste de comportamento.
- Backend/API: reutiliza somente as rotas existentes de status, leitura e aceite de Termos; sem mudança de contrato ou persistência.
- Sem mudança de elegibilidade/cobrança, upload, schema, publicação dos Termos ou estado de produção.
