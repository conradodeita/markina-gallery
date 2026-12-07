## Context

CI da main 47832345301 verde no produto efa76b94. Web imagem 94fb09fb7ded, API 9d3fc8d00c37 e proxy 96868d9fa38f saudáveis no inventário anterior. Proprietário autorizou preparar e publicar nesta janela.

## Decisions

Fixar ancestry, versão e hash da migração antes de tocar o banco. Executar só a expansão PostgreSQL numa transação com lock e limites, e provar a versão antes do commit. Reusar lock de publicação, provas de identidade, modelagem e troca por ID. Fixar artifacts ARM64, prova de recuperação, snapshot dos peers e aprovação do environment ao inventário atual. Reter contêineres anteriores. Em recuperação, retornar API/web anteriores e manter a coluna nullable. Não alterar executores históricos nem usar a rota web-only para a migração.
