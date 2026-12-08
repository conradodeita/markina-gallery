# Publicar API e web no schema 0135

Usar o canal protegido de API e web com `profile=api-web`. O processo usa o domínio `https://markina.pickyourpic.com.br` e o proxy existente em `127.0.0.1:8080`. Apenas API e web entram na troca. A reposição e o reload do proxy podem provocar uma breve indisponibilidade HTTP. O schema, os workers, os volumes e os serviços vizinhos são preservados.

1. Confirmar o CI da main que contém este perfil e conferir que o build de produto corresponde aos mesmos arquivos de aplicação.
2. Usar o SHA de produto `0a1eb1d2c6337405e6f332b2c5a0d0bed9843910` e o build ARM64 [48061781573](https://github.com/conradodeita/markina-gallery/actions/runs/48061781573), enquanto a evidência e o artefato estiverem válidos.
3. Após autorização, vincular o estágio ao fingerprint do manifesto. Executar o inventário protegido atual e aprovar o fingerprint retornado para a troca.
4. Após a troca, exigir `published_verified`, HTTPS saudável, schema 0135 e pares preservados. Em caso de falha, usar o inventário de recuperação e a aprovação específica do mesmo perfil. O journal fica em `/var/lib/markina-gallery/deploy-state/api-web-0135`.
