## Why

O worker de prévias está configurado com a imagem genérica de backup, sem RawTherapee. Com o ajuste ativo, as falhas mantêm as fontes temporárias até a expiração e podem ocupar todas as vagas de upload.

## What Changes

- Preparar um artefato ARM64 pelo Dockerfile dedicado e provar a execução do RawTherapee 5.13 em modo headless.
- Acrescentar um canal protegido para publicar somente o worker de prévias no schema 0135, com inventário e recuperação por identidade.
