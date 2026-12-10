# Plano protegido de publicação dos interruptores faciais

Estado posterior: a tentativa `48540628316` recusou antes da migration/troca. Inventário de recuperação confirmou schema 0135 e originais/peers preservados. Este plano é registro histórico; seguir `recovery-plan.md` para encerrar a tentativa, sem repetir esta publicação. Nova revisão de suporte exige reconciliação do manifesto e inventário/autorização próprios.

## Estado e limite de autorização

Preparo concluído com `prepared_verified` na [execução 48537517680](https://github.com/conradodeita/markina-gallery/actions/runs/48537517680), suporte/main `3ed3b3d1994f6dade74855ce044e07a070059a55`, produto `a5afe4a7c166844be395d167cbe0c8aa18c974d7`. CI push da main `48532714289` aprovada. API/web ainda usam as imagens anteriores; nenhuma migration ou troca foi executada.

Este documento prepara a revisão operacional, não autoriza publicação. O [inventário final 48539584345](https://github.com/conradodeita/markina-gallery/actions/runs/48539584345) concluiu com inventory_verified no SHA exato. Fingerprint exclusivo de publicação: `f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`. Não reutilizar o fingerprint do preparo como aprovação de publish.

## Candidatos preparados

Manifesto confirmado: `16e186b714cd984a51fad9a5b0c60f03123369c5482410b1eb9940b50aa94596`.

| Papel | Base preservada | Candidato preparado | Prova |
| --- | --- | --- | --- |
| API | `sha256:c09054ad7618278e43d763edcaf29123bdab7706e44301c3ef0be8b3bca47c87` | `sha256:0a3ed381181296f667e2206962c7486ce152d3ae3cb828e2862c8172420d3798` | `18a12c4d3b5d965c3d09d4c516ab6f1995478fa3771eb41e4ef18ad8767a017c` |
| Web | `sha256:eb2dd415e427d784d242445590bca6890cdac5242bd10d43ef99fc3d91925f74` | `sha256:126ebf61bfd4c9894ce329301791011c278f004891a83e43d3773989401a5230` | `08bab777d4b73acd99750cf90fd6ed8be69be7e120561bf25dea33677a15bfe9` |

As etapas api_verified, web_verified, inventory_after_build, manifest_write e completed foram registradas. Camadas/configuração da base, pacotes/modelos/fontes da API fora do delta e versões Node/Next/React foram comparados pelos contratos do preparador; pacote da migration e imports da API passaram no probe isolado. Essa evidência não equivale a uma busca real nem ao aceite autenticado do proprietário.

O execute do preparo durou 3 min 2 s (11:40:12–11:43:14 UTC de 10/12/2026), preservando os serviços. Esse tempo é de preparo, não uma estimativa de indisponibilidade da troca. Os candidatos legados sem manifesto permanecem preservados e fora da operação.

## Inventário e entrada a reconfirmar

Projeto `markina-gallery`, host inventariado `clearbudget-vnic`, aplicação `https://markina.pickyourpic.com.br`, entrada existente `127.0.0.1:8080`. Não criar portas/subdomínios nem alterar infraestrutura de terceiros. O inventário final confirmou API `a032fdc1b503`, web `97c3377098a6`, schema `20261207_0135`, serviços exigidos saudáveis e 91 peers com hash `f23b87a7068fb9a824e1efabd2eb58f20a3349d1da66d81f07717e89a2fa5b15`. Candidatos atuais e manifesto coincidem com a seção anterior; imagens legadas continuam preservadas. Main reconferida e sem avanço.

Disco livre: 113.000.538.112 bytes (aproximadamente 105,2 GiB). Amostra agregada de filas: 11 jobs queued, nenhum processing, zero esperas no tenant. Esses valores não congelam a fila; os consumidores continuam trabalhando. Backup: mesmo worker `a5621dafa0c9`, imagem `sha256:5c66ae1482a8a4f22bbb03e61b828bf7c9787613830e65a098b90c90b5be1dea`, configuração com hash `7561d4bdfeb09abd2908918329910229009995d42d7080ba055d2bfb297a453a`. Esse binding confirma a fonte do backup, não um backup novo já executado. A execução de publicação precisa produzir e verificar o snapshot consistente antes do DDL; falha impede a expansão.

## Efeitos propostos para uma execução autorizada

1. Revalidar SHA/CI, aprovação humana, imagens/provas, fingerprint e pares/peers sob o lock global existente. Criar e conferir os dois contêineres candidatos parados antes de tocar API/web ou banco; revalidar o estado.
2. Produzir e verificar backup PostgreSQL consistente pelo mecanismo global existente, com processo isolado, sem parar consumidores; não limpar snapshots. Sem recibo válido, não aplicar expansão.
3. Executar somente `20261207_0135 → 20261209_0136`, com hash de migration `59c5b20362bbdc043baba5c2cbd79f67e0c5cde80227d02de6a541713cb3c412`, na transação do executor protegido. Lock timeout de 250 ms e statement timeout de 2 s por comando na conexão efetiva. Contenção/falha provoca recusa/rollback transacional sem matar sessões, repetir persistentemente DDL ou parar workers. Colunas novas começam verdadeiras para preservar a experiência existente.
4. Trocar somente API e web, nessa ordem, encerrando cada original de forma graciosa e retendo seus IDs/imagens. Manter rede, mounts, configuração e limites originais dos serviços. Confirmar saúde dos candidatos e peers; recarregar somente o nginx existente da aplicação para renovar upstreams.
5. Conferir schema 0136 e forma das colunas, identidade/saúde do par, HTTPS/local e peers. Registrar journal/recibo e limites de aceite. Só depois o proprietário valida Configurações → Funcionalidades e os controles na sessão autorizada; não criar busca biométrica real automaticamente.

## Impacto e preservações

Os workers geral, busca, manutenção, indexação e RawTherapee permanecem em execução, com as mesmas imagens, configuração, capacidade e filas. Jobs admitidos continuam duráveis e seus resultados podem ser retomados. Nenhum índice, modelo, referência, consentimento, retenção ou preferência existente é alterado pelo publicador.

Pode haver pausa temporária de API/web e da interface enquanto os originais saem e os candidatos ficam saudáveis; sua duração real ainda não foi medida em produção. A parada cooperativa tem limite de 120 s por serviço, sem SIGKILL, e a espera de saúde de 90 s por candidato. São limites de recusa, não uma promessa de tempo de indisponibilidade. O ensaio sintético local de ativação/saúde levou 3,920 s, sem estimar o tempo no Oracle. O plano final precisa apresentar essa limitação expressamente antes de pedir aprovação de publish. Processamento facial preservado não significa disponibilidade contínua da interface.

## Recuperação condicionada e verificações

Falha não autoriza downgrade, restauração do banco ativo, limpeza de fila, exclusão de candidatos ou repetição do publish. Preservar 0136 se a expansão concluiu. Recuperação própria usa inventário/fingerprint e revisão protegida, retornando somente API/web originais compatíveis com a expansão, sem tocar workers ou terceiros.

Se qualquer preferência restrita já tiver sido salva, recusar retorno automático à API antiga, que não aplica esses controles. O executor confere antes e após a parada graciosa da API candidata; gravação concorrente restritiva provoca retomada do candidato e recusa da recuperação antiga. A autorização de publicação deve distinguir a estratégia de recuperação da execução de uma recuperação ainda não inventariada.

## Próximo gate

Inventário final, fingerprint, candidatos/provas, entrada, recursos e binding do backup conferidos. Task 5.1 concluída com os limites acima. Solicitar autorização explícita do proprietário para publicar somente esse produto com backup verificado, expansão 0136 e troca de API/web, admitindo a pausa temporária de interface descrita, preservando workers, jobs e artefatos anteriores.

O proprietário autorizou a task 5.2 neste chat, respondendo para prosseguir à solicitação específica de backup verificado, expansão 0136 e troca somente de API/web, com preservação dos workers e possível pausa de interface explicitadas. Encaminhada [publicação 48540628316](https://github.com/conradodeita/markina-gallery/actions/runs/48540628316), `publish`, release e approval iguais a `f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`, no SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`. A execução ainda depende da revisão do environment production; task não concluída sem recibo/verificações.

Não autoaprovar o gate. Inventário/SHA divergentes exigem nova revisão antes de efeitos; a autorização de publicação não permite recuperar sem o inventário/gate próprios, baixar schema, cancelar buscas, parar workers ou alterar infraestrutura de terceiros.
