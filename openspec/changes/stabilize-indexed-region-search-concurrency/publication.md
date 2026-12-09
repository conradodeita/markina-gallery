# Preparação de publicação facial no schema 0135

## Autorização e escopo

Em 09/12/2026, após recomendação de integração/publicação controlada da correção local, o proprietário solicitou aproveitar o momento sem uso de reconhecimento facial para implementá-la. Preparar a integração e o caminho protegido de publicação, respeitando os gates humanos existentes. Não autoriza mudança de capacidade, modelos, pesos, thresholds, retenção, schema ou credenciais. Preservar RawTherapee e a exceção pendente do lote anterior.

## Main e inventário somente leitura

Remoto main `c72f40ec6be08e1281d349defc08edcaff35a07c`; worktree/branch dedicadas continuam baseadas nessa revisão. API/web em produto `b24e76e0`, schema `20261207_0135`. Host `clearbudget-vnic`, aplicação `https://markina.pickyourpic.com.br`, proxy atual `127.0.0.1:8080`; serviços observados saudáveis e disco com 107 GiB disponíveis.

Em 09/12 às 00:51 BRT aproximadamente, a consulta READ ONLY encontrou uma busca por upload ainda searching/processing, e oito cleanups queued com available_at futuro. O pedido de janela sem uso não substitui essa verificação: não interromper a busca ativa; a publicação precisa revalidar a drenagem sob lock antes da troca.

| Serviço | Contêiner atual (prefixo) | Imagem atual (prefixo) | Limites atuais |
| --- | --- | --- | --- |
| API | 9211a23d3369 | 427745816ee8 | Sem teto específico observado |
| web | 97c3377098a6 | eb2dd415e427 | Sem teto específico observado |
| face-search-worker | bda8017ec6d2 | f81cf4a7606d | 0,75 CPU / 512 MiB |
| face-maintenance-worker | b04c57313a63 | ed8e1b063411 | 0,25 CPU / 256 MiB |
| face-index-worker | b2451302c598 | fdb6e5830f9e | 1 CPU / 768 MiB |
| preview-adjustment-worker | 9a2bcc92e6f5 | 0d32ad3b30ea | 0,5 CPU / 768 MiB |

O worker de prévias permanece fora do escopo da troca e conserva a imagem dedicada com RawTherapee 5.13. Busca e manutenção faciais usam imagem-base de revisão `09d5dfd4`; indexador usa `3e80c336`. Esses runtimes precisam receber os módulos afetados de forma compatível, sem substituir suas dependências/modelos por um build novo não comparado.

## Caminho de publicação

O publicador `login-photo-0135-publication.yml` cobre apenas API/web e não resolve os workers faciais. O publicador de upload fixa o indexador histórico e um baseline anterior de API/web; o operador histórico de restauração facial fixa schema 0090. Não executá-los diretamente para esta correção nem retirar seus checks para forçar compatibilidade. Preparar uma operação específica ao inventário atual, reutilizando as provas/journal/bloqueios e gates aplicáveis, com testes sintéticos antes da execução.

Plano: obter CI da correção integrada, preparar candidatos a partir das imagens exatas inventariadas com somente os módulos revisados, provar preservação de dependências/modelos/configuração, inventariar os serviços fora da troca, aguardar jobs ativos terminarem, substituir somente os serviços afetados retendo originais para recuperação e validar saúde/schema/HTTPS. Manutenção/consumidores devem ser coordenados para não disputar tarefas durante a troca; nenhuma exclusão de fila ou referência é permitida. O plano final e seu inventário serão apresentados antes de executar a publicação. Publicação ainda não realizada.
