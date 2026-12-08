## 1. Correção e validação

- [x] 1.1 Reproduzir a ausência de foto na origem pública da conta legada e corrigir a seleção nos dois endpoints. Em produção, consulta somente leitura confirmou referência válida e arquivo presente, origem HTTPS configurada e uma conta ativa sem hostname próprio. O endpoint anônimo entregava `login_photo_url: null`. Dois testes reproduziram esse resultado antes da alteração.
- [x] 1.2 Verificar isolamento, ausência de cache, contextos de sessão/convite, lint e OpenSpec. Vinte testes do resolver e da marca passaram em PostgreSQL sintético, incluindo substituição da foto, hosts canônicos distintos, origem ambígua, host reservado e convite inválido. Ruff e OpenSpec strict aprovados. Revisão do diff limitada aos dois endpoints, sem refatoração fora do escopo.

## Workflow follow-up

- Publicação em produção depende da revisão, CI e autorização operacional deste hotfix. Preservar a foto gravada e o schema 0135.
