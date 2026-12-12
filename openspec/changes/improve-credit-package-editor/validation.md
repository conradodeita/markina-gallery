# Evidências de validação

## Falha na criação

A consulta somente leitura de 12/12/2026 confirmou seis respostas HTTP 422 em produção entre 18h39 e 18h52, horário de Brasília. O proprietário recebeu “Confira os dados da solicitação.”, que o manipulador da rota usa para erros de validação de entrada. API e frontend estavam saudáveis. O acesso à aba compartilhada falhou antes da leitura dos campos, e os logs consultados registram o status, sem a causa específica.

Em teste sintético, o modelo real recusou preço com moeda ausente e aceitou o mesmo payload com BRL. O teste React da criação com preço e moeda vazia falhou antes da correção e passou depois. O formulário passou a orientar a correção e manter o rascunho, com BRL visível como exemplo. Passaram os 21 testes da página de créditos após a correção e antes da troca do seletor.

## Escolha e leitura dos ícones

Passaram 22 testes sintéticos na API, incluindo a aceitação dos 16 novos identificadores, a rejeição de valores desconhecidos e a persistência junto a um ícone existente. O teste confere a leitura no catálogo do fotógrafo, a compatibilidade com clientes anteriores e a restrição de edição ao proprietário.

Na rota local `/admin/credits`, com API sintética, Chrome 158, Edge 159, Firefox 162 e o WebKit 27.2 do Playwright passaram na seleção com teclado, na independência entre benefícios, na criação após corrigir a moeda, na reabertura e na conferência da mesma ilustração no cartão de compra. Foram testadas larguras de 320, 390, 820 e 1440 pixels, com duas, três, seis e dez colunas e sem rolagem horizontal na grade. Chrome, Edge e WebKit também passaram na seleção com toque emulado.

O seletor nativo por nome e suas regras de estilo foram substituídos pela grade. O editor, o catálogo e o resumo de seleção continuam usando o mesmo componente de ícone. Passaram os 60 testes da área de créditos.

## Verificações de integração

Passaram o Ruff com a configuração do repositório para os arquivos Python alterados, o lint do frontend, o typecheck e o build de produção do Next.js. O lint do frontend reportou 32 avisos em arquivos fora do diff. Passaram também a validação estrita da change e a inspeção do diff.

A publicação em produção requer aprovação operacional específica após a revisão do candidato.
