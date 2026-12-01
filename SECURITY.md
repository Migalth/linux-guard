# Política de Segurança do Linux Guard

## Escopo

Esta política cobre vulnerabilidades no código do **Linux Guard** (backend
Python/FastAPI, interface gráfica PySide6, ícone de bandeja, scripts de
instalação/empacotamento e serviços systemd).

Ela **não** cobre vulnerabilidades no motor ClamAV em si — o Linux Guard
apenas orquestra uma instalação do ClamAV já presente no sistema. Para
vulnerabilidades no ClamAV, reporte diretamente ao projeto ClamAV/Cisco:
https://www.clamav.net/reports/vulnerabilities

## Como reportar uma vulnerabilidade

**Não abra uma issue pública** para vulnerabilidades de segurança. Em vez disso:

1. Envie um relatório detalhado por e-mail para o mantenedor do projeto
   (veja o `README.md` para o contato atualizado), incluindo:
   - Descrição da vulnerabilidade e impacto potencial
   - Passos para reproduzir (proof of concept, se possível)
   - Versão do Linux Guard, distribuição e versão do ClamAV usadas
2. Você deve receber uma confirmação de recebimento em até 5 dias úteis.
3. Pedimos um prazo razoável (normalmente até 90 dias) para desenvolver e
   distribuir uma correção antes de qualquer divulgação pública, mas estamos
   abertos a negociar esse prazo conforme a severidade e complexidade.

## Áreas de atenção conhecidas (para quem for revisar o código)

Como o projeto orquestra um antivírus e manipula arquivos potencialmente
maliciosos, as áreas abaixo merecem atenção redobrada em qualquer
contribuição ou auditoria:

- **`backend/clamav_engine.py`**: construção de comandos `subprocess` a
  partir de caminhos fornecidos pelo usuário (varredura personalizada). Os
  caminhos são passados como argumentos de lista (não via shell), o que evita
  injeção de shell, mas qualquer mudança aqui deve preservar isso — nunca
  usar `shell=True` com entrada do usuário.
- **Quarentena**: arquivos detectados são movidos para
  `~/.linuxguard/quarantine`. A pasta recebe permissões `0700` e o índice
  `meta.json`, `0600`; os arquivos continuam no disco em seu formato original
  e não são criptografados. A restauração bloqueia sobrescrita de arquivos.
- **Backend local (`127.0.0.1:8756`)**: exige um token aleatório por usuário,
  guardado em `~/.config/linuxguard/api.token` com permissões `0600`; a pasta
  de configuração usa `0700`. O token protege contra chamadas HTTP locais
  anônimas, mas não contra malware executando como o próprio usuário (que
  pode ler o token). Não exponha o backend em `0.0.0.0` nem em interfaces de
  rede.
- **`freshclam`/privilégios**: o backend tenta evitar rodar como root
  permanentemente; mudanças na lógica de `sudo -n` em `run_freshclam()`
  devem preservar o princípio de nunca pedir senha de forma bloqueante em um
  processo de background.
- **Scripts de instalação/empacotamento**: rodam com privilégios elevados
  em trechos pontuais (`sudo apt install`, etc.) — qualquer script novo
  deve minimizar o que roda como root e nunca baixar/executar código de
  fontes não verificadas.

## Boas práticas para quem usa o Linux Guard

- Mantenha o ClamAV e suas assinaturas sempre atualizados (o Linux Guard
  ajuda com isso, mas a responsabilidade final de manter o sistema seguro é
  do usuário).
- Trate a quarentena como um local sensível: arquivos ali continuam sendo o
  malware original, apenas isolados.
- Não exponha o backend (`127.0.0.1:8756`) para fora do localhost sem
  adicionar autenticação — ele foi desenhado assumindo acesso local apenas.
