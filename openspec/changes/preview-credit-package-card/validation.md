# Validação

Em 12/12/2026, passaram 68 testes direcionados de Créditos e aparência, a checagem de contraste das dez paletas nos modos claro e escuro, o OpenSpec estrito, o lint sem erros com 32 avisos preexistentes e o build Next.js com Webpack e checagem TypeScript. O build local reutilizou as dependências de outro checkout com lock idêntico. O empacotamento standalone local avisou sobre arquivos fora da raiz de rastreamento.

Na rota local `/admin/credits`, com sessão sintética de proprietário e APIs interceptadas, Chrome, Edge, Firefox e WebKit passaram em larguras de 320 e 1440 pixels. O ensaio verificou atualização ao editar, preço formatado, ícone selecionado, mudança efetiva do degradê ao trocar a aparência, isolamento dos tokens do documento, empilhamento em tela estreita e ausência de requisições de gravação ou compra. O teste de edição confere a limpeza de opções e a manutenção do valor em centavos na gravação.

A revisão do diff confirmou a substituição da renderização inline pelo cartão compartilhado. A abertura do checkout e o retorno de foco continuam no caminho de compra existente. O formulário mantém os campos, a confirmação e a ordem dos dados usados na assinatura idempotente.

A change parte do produto integrado no PR #547. A publicação protegida 0137 no PR #548 continua vinculada a esse produto. Se a prévia entrar em main antes da publicação 0137, o canal protegido precisa de revisão do SHA de produto e nova validação das imagens correspondentes.
