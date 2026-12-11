# Plano de recuperação da tentativa recusada

## Resultado autorizado

Proprietário autorizou este plano no chat e aprovou o gate production. A [recuperação 48543101310](https://github.com/conradodeita/markina-gallery/actions/runs/48543101310) concluiu com `recovered_verified`, schema `20261207_0135` e os mesmos IDs originais de API/web abaixo. O executor verifica peers após as duas restaurações, saúde/schema e HTTP antes do recibo. GET público posterior da aplicação e de `/api/health`: HTTP 200. Main permaneceu no suporte aprovado. Não houve nova publicação ou migration; detalhes em validation.md.

## Inventário verificado

O [inventário somente leitura 48541370886](https://github.com/conradodeita/markina-gallery/actions/runs/48541370886) concluiu com `recovery_inventory_verified`, após revisão production do proprietário `conradodeita`. SHA de suporte/main mantido em `3ed3b3d1994f6dade74855ce044e07a070059a55`.

- Release da tentativa: `f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`.
- Fingerprint próprio da recuperação: `ccfa4266255ee9ba2fe76050d81969c28c4f9346acdc2bdbc7abaace464748c4`.
- Journal: `5b7f9133c567b175394cb65770a402eb374b95288983c41cc8b11781bcb6e857`.
- Schema observado: `20261207_0135`; `migration_success=false`, zero tenants restritos e nenhum oneoff transitório remanescente.
- API original: `a032fdc1b503ce72caafde2f907cf79eef43cdbc79049f239c25ef4e7a2812f7`; nome canônico. Configuração e fingerprint de estado iguais aos do inventário aprovado `48539584345` (incluindo execução, saúde, início e contador de reinícios).
- Web original: `97c3377098a639e5ce47b12cc0135ed9b68a72b74cc2e2081fd5f98556aacb4a`; nome canônico, configuração e estado também iguais ao inventário anterior.
- API candidata: `708877c699d1a8bcd11be91d34c35bc02da82df37deed757be13a06400631be8`, nome `pyp-facial-photo-0136-staged-api-f73af155b342`, parada.
- Web candidata: `c6b3c92ab46819ed4b6d8506ff9fa9362299712a2e3e18361d0326532ed72c82`, nome `pyp-facial-photo-0136-staged-web-f73af155b342`, parada.

O inventariador conferiu imagens, configurações, redes, identidades registradas no journal e peers, excluindo apenas os candidatos conhecidos. O digest de peers permanece o aprovado `f23b87a7068fb9a824e1efabd2eb58f20a3349d1da66d81f07717e89a2fa5b15` (91 peers). A fronteira da recusa e o schema observado confirmam que a expansão não ocorreu; não houve troca dos originais.

## Operação específica a autorizar

Usar o workflow existente no mesmo SHA, `operation=recover`, release acima e `approval=ccfa4266255ee9ba2fe76050d81969c28c4f9346acdc2bdbc7abaace464748c4`, sob nova revisão production. A autorização anterior de publish não cobre esta recuperação.

1. Revalidar o inventário de recuperação e seu fingerprint sob o lock global. Divergência recusa antes de efeitos.
2. Conferir novamente que os candidatos não estão rodando; renomear somente os dois candidatos para seus nomes `abandoned`, mantendo IDs e imagens. Nenhuma exclusão de artefato ou restauração de banco.
3. Preservar os originais nos nomes canônicos e em execução. No estado inventariado, não há parada, reinício ou troca de API/web; conferir saúde/configuração dos mesmos IDs.
4. Conferir peers e schema 0135; executar a recarga graciosa já prevista do nginx existente da aplicação e conferir saúde HTTP/HTTPS. Registrar `recovered_verified` somente após essas verificações.

Projeto `markina-gallery`, host `clearbudget-vnic`, domínio `https://markina.pickyourpic.com.br`, entrada `127.0.0.1:8080`. Sem nova porta/subdomínio, mudança de proxy, configuração, limites, volumes ou recurso de terceiros. Nenhum worker, engine, modelo, índice ou fila é alterado. O estado conferido permite concluir sem parada dos serviços ativos; falhas continuam recusadas e não autorizam ação corretiva adicional.

## Limite e continuidade

Este plano só encerra a tentativa recusada; não publica os interruptores, não aplica migration e não autoriza merge. Manter a main no suporte atual até o recibo de recuperação. A correção local da passagem dos candidatos pode seguir em branch/CI.

Antes de nova publicação, reconciliar também a seleção do manifesto: o arquivo atual é indexado apenas por produto e fixa o suporte antigo. `read_manifest` recusa outro suporte e `prepare` recusa manifesto existente. Não apagar, sobrescrever, adotar nem alterar esse manifesto como atalho; uma solução revisável de continuidade precisa preservar a evidência anterior e os gates por revisão. Nenhuma mudança desse contrato está implementada neste hotfix.
