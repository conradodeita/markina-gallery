## Why

A recuperação seletiva compatível com o schema 0138 tem imagens ARM64 preparadas e ensaio sintético verificado. O publicador anterior está vinculado a outra imagem e consulta o PostgreSQL durante o inventário.

## What Changes

- Adicionar um inventário protegido e somente leitura para o candidato 31b8396d.
- Vincular a configuração observada, os contêineres ativos e as imagens preparadas em um fingerprint para revisão operacional.

## Impact

- Affects specs: deployment-operations.
- Affects code: workflow manual de inventário e coletor de metadados no Oracle.
