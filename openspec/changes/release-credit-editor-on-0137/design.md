# Design

## Context

O recibo da publicação 0137 registra as imagens ativas `sha256:ffac67c09469ce6237a0f4c3940c6fcd5711d83ad9aad9dd1fa007ee6ae750b8` e `sha256:b10f2d488fc3f38d1c24a1317975053820fadd91bada6756e151e6dc5c744612`, reconfirmadas saudáveis no Oracle. A comparação entre a fonte dessa publicação, `1d7fa4710de1e44070e809e8e5df1065f01545c8`, e a fonte do PR #550 encontrou o delta de aplicação em `backend/app/main.py` e no diretório `frontend/app/admin/credits/`. As migrations, dependências de frontend/backend e arquivos Docker comparados permanecem iguais.

O diagnóstico da ponte instalada retornou `handoff_unregistered_or_missing_container`. O fluxo de adoção existente recusa revisões diferentes de 0126. O teste executou os modelos Pydantic reais a partir das duas revisões com dados sintéticos. Ambas aceitaram `gallery`. A API publicada recusou `lock` e a candidata aceitou. [CI integrada](https://github.com/conradodeita/markina-gallery/actions/runs/49036030426) · [Publicação 0137](https://github.com/conradodeita/markina-gallery/actions/runs/49027931378) · [Preparação revertida](https://github.com/conradodeita/markina-gallery/actions/runs/49039060568)

## Decisions

1. Criar um perfil dedicado ao delta do editor já integrado. Reutilizar primitives do caminho 0137 para lock, prova de imagem, clonagem de configuração, journal, verificação dos pares e saúde quando os contratos coincidirem. O novo perfil usa um journal próprio e exige a revisão 0137 nos inventários inicial e final. Preservar o contrato histórico de expansão.
2. Vincular imagens de origem à publicação comprovada, candidatos ARM64 aos blobs do produto e aprovações ao inventário e aos fingerprints correspondentes. Construir a API sobre a imagem ativa com a alteração exata do módulo da rota. Para o frontend, partir das fontes e dependências fixadas, com prova da identidade da imagem e dos artefatos compilados. Conferir o delta de arquivos e configurações.
3. Ativar e verificar primeiro a API compatível com os dois conjuntos de ícones. Confirmar funcionamento com o frontend anterior antes de habilitar o frontend novo. Preservar os IDs e provar a saúde dos contêineres fora do escopo. Ensaiar em ARM64 isolado com PostgreSQL sintético e serviços externos de pagamento simulados.
4. Associar a recuperação à fase. Antes da exposição da grade, o par anterior pode voltar após prova de compatibilidade com os dados. Depois da exposição, priorizar a recuperação do frontend preservando a API compatível. A restauração plena exige API comprovadamente compatível com todos os identificadores já persistidos e a preservação do JSON. Na ausência dessa prova, recusar a restauração automática. Validar que a recuperação do frontend preserva a edição e a leitura dos dados. Se exibir o ícone padrão para identificadores novos, registrar a limitação visual no plano de recuperação.
5. Publicar mediante revisão específica de inventário e impacto. Preservar os binários e contêineres de recuperação até a conferência de saúde, schema e identidade da publicação. A prova sintética da compra cobre a preparação e o snapshot do pedido sem processar pagamentos reais.

## Risks / Trade-offs

- Uma API anterior pode rejeitar dados válidos gravados pela nova versão. A prova deve cobrir falha parcial, novas gravações e reabertura.
- A troca dos dois serviços pode interromper requisições. Medir parada graciosa, tempo de saúde e recuperação durante o ensaio.
