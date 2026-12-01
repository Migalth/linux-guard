# Linux Guard 🛡️

**Versão 1.0.0**

> Release 1.0.0: consolidação de versão, metadados de versão expostos na API e revisão de documentação/empacotamento.

Antivírus com interface gráfica para Linux, com helper nativo opcional C/Assembly, ícone de bandeja, execução
em segundo plano e varredura rápida/completa/personalizada.

- **Helper nativo opcional:** C + Assembly x86_64 para operações de baixo nível em buffers; fallback C/Python em outras arquiteturas. Não substitui nem acelera automaticamente o motor ClamAV.
- **Motor:** [ClamAV](https://www.clamav.net/) (binários oficiais instalados no sistema — `clamscan`/`freshclam`)
- **Backend:** Python (FastAPI) — orquestra o ClamAV via subprocess e expõe uma API HTTP local
- **Interface gráfica:** Python (PySide6/Qt6) — janela principal + ícone de bandeja

O Linux Guard não reimplementa a detecção de vírus: ele é uma camada de
orquestração e experiência de uso em cima do motor real do ClamAV.

## Novidades da versão 1.0.0

- Versão de aplicativo exibida nos metadados de saúde e no endpoint de versão da API.
- Arquivo `VERSION` para identificar claramente a release do projeto.
- Scripts de empacotamento Debian, RPM e Arch alinhados para `1.0.0`.
- Documentação e comandos de instalação revisados para a nova versão.

## Funcionalidades

- **Detecção automática de idioma**: a interface segue o idioma do seu
  sistema operacional (variáveis `LANGUAGE`/`LC_ALL`/`LANG` do Linux).
  Suporta português, inglês e espanhol; se o idioma do sistema não for
  nenhum desses, usa inglês como padrão.
- **Proteção em tempo real**: monitora Downloads, Desktop, Documentos e /tmp
  (via inotify) e escaneia automaticamente qualquer arquivo novo ou
  modificado nessas pastas, sem precisar rodar uma varredura manual. Liga/desliga
  com um botão na aba Varredura ou pelo ícone de bandeja.
  > ⚠️ **Escopo limitado por design:** só essas 4 pastas são monitoradas
  > continuamente. Um arquivo malicioso salvo em qualquer outro lugar (ex:
  > `~/.config`, `~/.local/share`, um pendrive montado fora dessas pastas)
  > **não é detectado automaticamente** — só apareceria numa varredura
  > "completa" ou personalizada apontada para lá. Não trate a proteção em
  > tempo real como cobertura total do disco.
- **Varredura rápida, completa e personalizada**, com progresso em
  tempo real (arquivo atual, tempo decorrido, % concluído) e cancelamento
  que não trava a interface. A rápida cobre a pasta pessoal do usuário;
  a completa tenta percorrer `/` e depende das permissões do usuário.
- **Quarentena completa**: visualizar, restaurar ou excluir definitivamente
  (com confirmação) arquivos detectados como ameaça.
- **Ícone de bandeja** mostrando o estado de proteção (ativo/pausado/erro),
  o resultado do último escaneamento, e acesso rápido para pausar ou abrir
  a janela principal.
- **Execução em segundo plano** e **início automático com o sistema**,
  ambos opcionais, reversíveis a qualquer momento, implementados como
  serviços de usuário do systemd (`systemctl --user`) — nunca exigem
  privilégios de root de forma permanente.
- **Notificações do sistema** para ameaça detectada, quarentena concluída,
  atualização de assinaturas e falhas.
- **Atualização automática de assinaturas** (freshclam), com data da última
  atualização visível na interface.
- **Histórico e logs** navegáveis na interface, exportáveis em CSV ou JSON.
- **Configurações de uso de CPU** (baixo consumo / normal / prioridade alta)
  para controlar o impacto das varreduras em máquinas em uso.

## Helper nativo C + Assembly (opcional)

O diretório `engine/` contém uma biblioteca auxiliar de processamento de bytes.
Em x86_64, se `nasm` e um compilador C estiverem instalados, ela compila a
rotina Assembly; sem NASM ou em outras arquiteturas, compila o fallback C.
Se a biblioteca não puder ser carregada, o Python usa seu fallback seguro.

```bash
sudo apt install build-essential nasm
./engine/native/build_native.sh
python3 engine/tests/test_native_accel.py
python3 engine/tests/benchmark_native.py
```

O benchmark mede somente a primitiva de contagem de bytes, não a velocidade
de uma varredura antivírus. O ClamAV continua fazendo a detecção de ameaças.

## Instalação

### Opção 1: instalação automática (recomendada — qualquer distro)

Um único comando detecta sua distribuição (Debian, Red Hat, Arch, SUSE ou
independente) e instala tudo sozinho: ClamAV, ambiente Python, dependências
e atalho no menu de aplicativos. Não exige configuração manual.

```bash
git clone <este repositório> linuxguard   # ou descompacte o linuxguard.zip
cd linuxguard
bash scripts/install_auto.sh
```

Ao final, abra pelo menu de aplicativos (procure "Linux Guard") ou rode
`./scripts/run.sh`. Só pede `sudo` nos pontos que realmente precisam
(instalar pacotes do sistema) — o resto roda como seu usuário normal, e o
script pode ser rodado de novo a qualquer momento sem problema (ele detecta
o que já está instalado e só refaz o que faltou).

**PC (x86_64) e ARM 64-bit (Armbian, Arch Linux ARM, Raspberry Pi 4/5...)**
são suportados igualmente: o PySide6 (interface gráfica) publica pacote
pronto para as duas arquiteturas no repositório oficial do Python (PyPI),
então `pip install` já baixa a versão certa sozinho, sem precisar compilar
nada. ARM de 32-bit (armv7l) não tem esse pacote pronto — o instalador
avisa e segue só com o motor de varredura (sem a janela gráfica) nesse caso.

### Opção 2: pacote da sua distribuição

**Debian/Ubuntu/Mint/Pop!_OS** (`.deb`, testado com `dpkg-deb` neste projeto):

```bash
git clone <este repositório> linuxguard   # ou descompacte o linuxguard.zip
cd linuxguard
bash scripts/build_deb.sh
sudo apt install ./dist/linuxguard_1.0.0_all.deb
```

**Fedora/openSUSE/RHEL** (`.rpm`, spec fornecido em `packaging/rpm/` — veja a
nota de transparência abaixo):

```bash
rpmbuild -bb packaging/rpm/linuxguard.spec
sudo dnf install ~/rpmbuild/RPMS/noarch/linuxguard-1.0.0-1*.rpm
```

**Arch/Manjaro** (`PKGBUILD` fornecido em `packaging/arch/` — veja a nota de
transparência abaixo):

```bash
cd packaging/arch
makepkg -si
```

> **Nota de transparência:** o pacote `.deb` foi construído e inspecionado
> de verdade neste projeto (`dpkg-deb --build`/`--contents` confirmam a
> estrutura correta). Os arquivos `.spec` (RPM) e `PKGBUILD` (Arch) seguem a
> estrutura padrão de cada formato e foram revisados com cuidado, mas não
> puderam ser testados com `rpmbuild`/`makepkg` de verdade no ambiente onde
> este projeto foi construído (ferramentas não disponíveis). Se encontrar
> algum ajuste necessário, abra uma issue.

### Opção 3: instalação manual (qualquer distro)

```bash
git clone <este repositório> linuxguard
cd linuxguard
./scripts/install.sh
```

Isso vai:
1. Instalar o ClamAV no sistema (`apt`, `dnf` ou `pacman`, detectado automaticamente)
2. Criar um ambiente virtual Python (`.venv`)
3. Instalar as dependências Python (`fastapi`, `uvicorn`, `PySide6`)

## Rodando o app

```bash
./scripts/run.sh
```

Ou, depois de instalar o atalho (veja abaixo), procure "Linux Guard" no seu
menu de aplicativos.

## Executando em segundo plano / iniciar com o sistema

Essas opções ficam na aba **Configurações** da interface, mas também podem
ser controladas por linha de comando (útil para scripts ou depuração):

```bash
./scripts/service_ctl.sh enable     # liga o serviço + autostart no login
./scripts/service_ctl.sh disable    # desliga tudo (reversível a qualquer momento)
./scripts/service_ctl.sh start      # inicia agora, sem alterar o autostart
./scripts/service_ctl.sh stop       # para agora
./scripts/service_ctl.sh status     # mostra o estado atual dos serviços
./scripts/service_ctl.sh uninstall  # remove as units completamente
```

Tudo isso usa `systemctl --user` — nenhum comando pede senha de root de
forma permanente. O estado atual é sempre visível na aba Configurações e
via `service_ctl.sh status`.

## Instalando o atalho no menu de aplicativos

```bash
./scripts/install_desktop_entry.sh
```

(Isso já é feito automaticamente se você instalou via `.deb`/`.rpm`/AUR.)

## Desinstalando

```bash
./scripts/uninstall.sh
```

Remove os serviços de segundo plano, o atalho do menu e, se você confirmar,
os dados do usuário (histórico, quarentena, configurações). Não remove o
ClamAV do sistema nem a pasta do projeto — veja a saída do script para as
instruções finais.

Se você instalou via `.deb`: `sudo apt remove linuxguard`
Se você instalou via `.rpm`: `sudo dnf remove linuxguard`
Se você instalou via Arch: `sudo pacman -R linuxguard`

## Testando

```bash
./scripts/test.sh
```

Esse script:
- Confirma que o ClamAV está instalado e responde
- Sobe o backend real com timeouts corretos (sem race conditions) e testa os
  endpoints HTTP
- Roda uma varredura real contra o arquivo de teste **EICAR** (o padrão da
  indústria para testar antivírus sem usar malware de verdade) e confirma
  que ele é detectado e colocado em quarentena
- Instancia a janela principal da GUI em modo offscreen para garantir que
  não há erros de importação/construção

## Arquitetura

```
linuxguard/
├── app.py                     # Ponto de entrada: sobe backend + abre GUI principal
├── backend/
│   ├── main.py                  # API FastAPI (endpoints HTTP)
│   ├── clamav_engine.py         # Integração com clamscan/freshclam, throttle de CPU/IO, quarentena
│   ├── scan_manager.py          # Scans/updates assíncronos, progresso ao vivo, cancelamento
│   └── store.py                 # Persistência (SQLite): histórico, logs, configurações
├── engine/                      # Helper nativo opcional C + Assembly
│   ├── native_accel.py
│   ├── native/fast_scan.c
│   └── native/fast_scan.asm
├── frontend/
│   ├── api_client.py             # Cliente HTTP (stdlib) que fala com o backend
│   ├── main_window.py            # Janela principal: Varredura, Quarentena, Histórico, Configurações, Status
│   ├── tray.py                   # Ícone de bandeja do sistema
│   └── notifications.py          # Notificações do sistema (notify-send)
├── systemd/
│   ├── linuxguard-backend.service   # Serviço de usuário: backend em segundo plano
│   └── linuxguard-tray.service      # Serviço de usuário: ícone de bandeja
├── scripts/
│   ├── install.sh                 # Instala tudo (ClamAV + venv + deps Python)
│   ├── install_auto.sh            # Instalação 100% automática (detecta a distro sozinho)
│   ├── install_clamav.sh          # Só o ClamAV
│   ├── install_desktop_entry.sh   # Instala o atalho no menu de apps
│   ├── uninstall.sh               # Desinstalação limpa
│   ├── service_ctl.sh             # Liga/desliga/status dos serviços de segundo plano
│   ├── run.sh / run_backend.sh / run_tray.sh / open_main_window.sh
│   ├── build_deb.sh               # Constrói o pacote .deb (testado)
│   └── test.sh                    # Testes automatizados de ponta a ponta
├── packaging/
│   ├── rpm/linuxguard.spec        # Spec RPM (Fedora/openSUSE)
│   └── arch/PKGBUILD              # PKGBUILD (Arch/Manjaro)
├── assets/                        # Logo oficial, ícones e estados da bandeja
├── linuxguard.desktop             # Arquivo .desktop (template)
├── SECURITY.md                    # Política de segurança e reporte de vulnerabilidades
├── LICENSE                        # MIT (código do Linux Guard; ClamAV é GPLv2 à parte)
└── requirements.txt
```

### Por que a GUI fala com o backend por HTTP em vez de chamar o ClamAV direto?

- O motor de scan roda em processos e threads separados da UI, então a
  interface nunca trava durante uma varredura longa — inclusive o
  cancelamento é assíncrono e não bloqueia a interface esperando o processo
  do ClamAV morrer.
- O backend pode continuar rodando como serviço de usuário mesmo com a
  janela principal fechada — é isso que viabiliza "executar em segundo
  plano" e o ícone de bandeja.
- O backend pode ser testado isoladamente (é exatamente o que `scripts/test.sh` faz).

## Segurança e privilégios

- O Linux Guard **não roda como root**. A instalação de pacotes do sistema
  (ClamAV) pede `sudo` pontualmente durante `install.sh`/pacotes de distro,
  mas o backend, a GUI, o tray e os serviços systemd rodam inteiramente
  como o seu usuário normal.
- `freshclam` tenta rodar sem privilégios elevados primeiro; só recorre a
  `sudo -n` (não-interativo) se detectar erro de permissão, e nunca fica
  esperando uma senha em um processo de background — se não houver `sudo`
  sem senha configurado, ele reporta o erro claramente em vez de travar.
- A API do backend escuta apenas em `127.0.0.1:8756` (localhost) e exige
  um token aleatório por usuário, armazenado com permissões restritas em
  `~/.config/linuxguard/api.token`. Isso bloqueia chamadas HTTP anônimas,
  mas não protege contra malware executando como o próprio usuário.

## Limitações conhecidas

- Depende do ClamAV estar instalado no sistema — não embute um motor de
  antivírus próprio.
- A proteção em tempo real (via inotify/`watchdog`) cobre apenas quatro
  pastas fixas — Downloads, Desktop, Documents e /tmp (veja a seção
  "Funcionalidades" acima). Ela **não é** um monitoramento residente de todo
  o sistema de arquivos: um arquivo criado ou modificado fora dessas pastas
  só é verificado se o usuário rodar uma varredura manual (personalizada ou
  completa) apontada para lá. Isso é uma limitação de escopo conhecida, não
  um bug — mas é importante não confundir "proteção em tempo real ativada"
  com "todo o disco monitorado o tempo todo".
- Arquivos em quarentena ficam isolados (movidos para fora do local
  original, impedindo execução acidental), mas não são criptografados no
  disco — continuam sendo o malware original, apenas isolados.
- Os instaladores `.rpm` e Arch (`PKGBUILD`) não foram testados com as
  ferramentas de build reais (veja nota na seção de Instalação).
- A varredura "completa" (todo o `/`) pode demorar bastante dependendo do
  tamanho do disco; use o modo de baixo consumo de CPU nas Configurações se
  for rodar em segundo plano numa máquina em uso.

## Reportando problemas de segurança

Veja [SECURITY.md](SECURITY.md) para a política de reporte de
vulnerabilidades — por favor não abra issues públicas para isso.

## Licença

Este projeto (código do Linux Guard) está sob licença MIT — veja
[LICENSE](LICENSE). O ClamAV, orquestrado mas não redistribuído por este
projeto, é licenciado separadamente sob GPLv2 pelo próprio projeto ClamAV/Cisco.

## Relatório local de arquivo

A aba **Relatório de arquivo** calcula hashes (MD5, SHA-1 e SHA-256), identifica metadados básicos e executa uma análise pontual pelo ClamAV. O arquivo não é enviado a serviços externos. A saída é um relatório local, não uma reputação multi-engine; resultado sem detecção não garante segurança.
