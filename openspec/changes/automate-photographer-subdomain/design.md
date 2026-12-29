## Context

O portal oferece a escolha após verificação de e-mail. A infraestrutura wildcard já passou pelo aceite operacional.

## Goals / Non-Goals

Eliminar a aprovação individual para escolhas novas e avisar o proprietário. Preservar reservas antigas e o Console para sua gestão.

## Decisions

A transação existente grava o host pronto e a evidência de ativação automática. A autenticação bem-sucedida no próprio host, com ou sem TOTP, serializa o enfileiramento por inscrição. O worker valida o destino contra o e-mail verificado do proprietário atual. O aviso contém o subdomínio e não inclui credenciais nem o e-mail do fotógrafo. A fila existente aplica a política de entrega e tentativas.

## Risks / Trade-offs

API e worker devem ser publicados juntos ou com o worker primeiro, para que o aviso novo seja reconhecido. O ensaio privado deve confirmar a rota wildcard e o recebimento antes da promoção.
