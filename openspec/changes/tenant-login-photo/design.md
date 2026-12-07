## Context

Foto de entrada por tenant.

## Decisions

Reutilizar ativos de marca e adicionar uma coluna nullable por migration aditiva. Compartilhar object-fit central entre login e prévia e compactar o layout inicial.

Resolver o tenant pelos contextos de marca já autorizados: sessão ou convite válido. A entrada genérica permanece com a foto padrão em telas elegíveis. O asset fica no volume de marca do tenant e participa da preservação de marca e da validação de integridade. A migração é 20261207_0135 após 20261204_0134. Os executores históricos mantêm os pins e recusam o novo head.

O smoke da imagem verifica em rede desabilitada que Alembic encontra a revisão 0135 e gera SQL de adição da coluna a partir de 0134. Também exige a recusa do executor histórico na imagem nova. A conexão usada para escolher o dialeto é fictícia e o Alembic usa modo SQL offline.
