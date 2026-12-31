# Proposal

## Why

Fotógrafos com site próprio podem oferecer a entrada para as fotos na página do evento. O piloto deve verificar se o convidado consegue confirmar o código recebido por WhatsApp e chegar à galeria certa pelo celular em um único fluxo.

## What Changes

- Oferecer um modal de login/cadastro incorporável, desativado por padrão e configurável por galeria no modo Padrão.
- Permitir ao fotógrafo autorizar uma origem HTTPS do seu site e copiar um trecho de incorporação com alternativa para abrir o link atual da galeria.
- Enviar o OTP para validação ao completar o campo e abrir a galeria automaticamente após a validação. Se o navegador bloquear a navegação, oferecer **Continuar para a galeria** com o código já validado.
- Manter a entrada pendente após validar o OTP se houver uma sessão ativa de outro cliente, até que a pessoa confirme a troca no Pick-your-Pic.
- Se a autorização expirar antes da conclusão, oferecer um novo código ou acesso pelo link direto vigente.
- Avisar o fotógrafo antes de substituir o link e oferecer o novo trecho depois da troca. O fotógrafo é responsável por republicá-lo no seu site.
- Permitir ao fotógrafo desligar a incorporação independentemente do link atual.

## Capabilities

### New Capabilities

### Modified Capabilities

- `auth` — acrescentar a entrada contextual de clientes pelo modal incorporado e a conclusão da autenticação no domínio do Pick-your-Pic.

## Impact

Editor de galerias, interface de login/cadastro, autorização contextual, sessão de cliente e cabeçalhos HTTP da rota incorporável. O piloto depende de validação em celular num site autorizado e de autorização explícita para qualquer execução em produção. A ativação para contas distintas depende do isolamento de tenants aplicável.

## Non-goals

Login administrativo incorporado, autenticação da conta do site do fotógrafo, galeria incorporada, liberação para modos restritos e lançamento geral.
