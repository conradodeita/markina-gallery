# Tasks

## 1. Editor de galeria
- [x] 1.1 Reproduzir e corrigir a orientação da etapa 04, conferindo limites do painel em desktop e celular com fixtures. Edge headless, 1440/390 px: texto desktop antes 78 px/144 px de altura, depois 486 px/24 px, em linha própria; celular preservado, sem overflow.
- [x] 1.2 Reproduzir e corrigir Vincular/Editar com nome longo na etapa 05, conferindo limites/legibilidade em desktop e celular com fixtures. Edge headless 1440/390 px: ambos os botões com mesma coordenada Y após correção; nome integral e ações dentro do card; celular passa grupo inteiro à linha seguinte.

## 2. Preço do pacote
- [x] 2.1 Exibir/receber preço decimal e converter no envio; testar exemplos, edição, vazio e inválidos nos componentes afetados. 15 testes do componente Créditos aprovados, incluindo 1,00→100, 2,00→200, 10,50→1050, edição, vazio, zero, negativo e formato inválido.

## 3. Orientação WhatsApp
- [x] 3.1 Aplicar a substituição literal solicitada e conferir texto e diff, sem mudar lógica. Diff contém exclusivamente a substituição do parágrafo solicitado em whatsapp-panel.tsx.

## 4. Fechamento proporcional
- [x] 4.1 Executar validações focadas, lint/typecheck/build frontend aplicáveis, OpenSpec estrito e revisão do diff/segredos; registrar resultados e manutenção limitada, sem suítes backend ou ensaio de deploy. 15 testes Créditos, Edge sintético 1440/390 px, ESLint dirigido, typecheck, build, OpenSpec estrito e diff check aprovados. Base main reconfirmada `f5697b30`; diff restrito aos quatro ajustes.

## Workflow follow-up
- Publicação, sincronização das specs e arquivo após revisão/autorização aplicável. Não declarar correções locais como entregues em produção.
