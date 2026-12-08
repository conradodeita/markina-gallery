## Decisions

O perfil explícito api-web é vinculado ao nome da execução aprovada, ao inventário e a um diretório de journal próprio. O perfil histórico mantém o schema de entrada e a sequência de backup e migração. O perfil novo exige 0135 antes e depois, prepara os mesmos dois modelos e não chama operações de backup ou migração. A recuperação também exige o schema atual.
