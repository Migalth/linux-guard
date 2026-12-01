# Changelog

## 1.0.0 — Release base consolidada

- Versão do projeto e metadados de empacotamento unificados em 1.0.0.
- Endpoint de saúde e endpoint de versão passam a informar `app_version`.
- Adicionado arquivo `VERSION` como referência de release.
- Documentação de release e comandos de instalação atualizados.
- Mantido o ClamAV como motor de detecção; o helper C/Assembly continua opcional e não é apresentado como motor antivírus.

### Recursos adicionais (mantendo 1.0.0)
- Adicionada aba de relatório local de arquivo com hashes, metadados e veredito ClamAV.
- O relatório é calculado localmente; nenhum arquivo/hash é enviado a terceiros.
- UI não chama API externa de reputação.
