## Why

Os ajustes de interface e API já passaram no CI. A produção já usa o schema 0135 e precisa de uma publicação sem migração.

## What Changes

- Adicionar um perfil de API/web para o schema atual ao canal protegido existente.
- Preservar autorização por fingerprint, modelos de containers, isolamento dos demais serviços e recuperação por identidade.
