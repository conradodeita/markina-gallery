## Decisions

O artefato usa o mesmo código de aplicativo da API atual e tem manifesto, identidade de imagem, hash do arquivo e prova de render sintético. As operações validam o CI da main, o run exato, o gate de produção e os fingerprints sob o lock comum. A publicação limita a troca ao consumidor exclusivo do ajuste e conserva o original. O candidato usa os limites, volume de derivados e rede interna existentes. A troca requer a saída graciosa do consumidor e verifica o RawTherapee ativo, o schema, HTTPS e a identidade dos contêineres fora da troca.

A ativação do ajuste na pasta afetada permanece uma operação separada. Ela está temporariamente desabilitada enquanto o upload e a entrega aos clientes seguem com as prévias convencionais.
