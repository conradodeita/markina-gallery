# Design

## Decisions

1. Extrair o cartão do catálogo para um componente compartilhado que recebe a oferta e, quando aplicável, uma função de compra. Reutilizar os estilos responsivos, o degradê, o efeito de vidro e os formatadores atuais.
2. Derivar o cartão de prévia do mesmo rascunho usado para a gravação. Reutilizar a normalização de campos, benefícios e valor monetário. Exibir valores incompletos com os estados de campo vazio. Mostrar o rótulo configurado em uma ação demonstrativa sem evento de compra.
3. Usar a lista existente de paletas e os mesmos tokens semânticos em um escopo CSS local de aparência. Iniciar em Neutros e Claro. O seletor simula qualquer combinação sem gravar a aparência global nem consultar ou alterar preferências do tenant.
4. Colocar a prévia ao lado dos campos em espaço amplo e abaixo dos campos antes da confirmação em espaço estreito. Identificar o estado de pacote inativo, que permanece fora da vitrine.

## Risks / Trade-offs

Validar que a extração preserva abertura e foco do checkout, estados indisponíveis e a leitura dos textos em larguras estreitas. O simulador representa a aparência escolhida no controle de prévia e o cartão de uma oferta, com os dados disponíveis no rascunho.
