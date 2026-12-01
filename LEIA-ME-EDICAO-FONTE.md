# Linux Guard — edição de código-fonte

Esta pasta contém o código-fonte do Linux Guard, adaptado a partir do ZIP
fornecido. A interface foi ajustada para um tema claro com verde, inspirado
nas referências visuais enviadas.

## O que o programa realmente faz

O Linux Guard é uma interface e camada de gerenciamento para o **ClamAV**.
A detecção é feita pelo ClamAV instalado no computador — este projeto não
cria um motor antivírus próprio e não substitui uma suíte de segurança
profissional. A indicação de proteção só é confiável quando o ClamAV e suas
assinaturas estão instalados/atualizados e os recursos correspondentes estão
funcionando.

A proteção em tempo real herdada monitora apenas as pastas configuradas no
código (`Downloads`, `Desktop`, `Documents` e `/tmp`, quando existentes).
Isso não equivale a monitoramento integral do disco. Leia `SECURITY.md` e o
README original antes de ativar os recursos.

## Requisitos

- Linux com ambiente gráfico (X11 ou Wayland)
- Python 3.10 ou superior
- ClamAV (`clamscan` e `freshclam`)
- Dependências Python listadas em `requirements.txt`

## Instalação e execução

Na pasta `linuxguard`:

```bash
bash scripts/install.sh
./scripts/run.sh
```

O instalador pode solicitar `sudo` para instalar pacotes do sistema. Revise
o script antes de executá-lo. Para instalar apenas as dependências Python,
crie um ambiente virtual e use `pip install -r requirements.txt`, depois
instale o ClamAV pelo gerenciador de pacotes da sua distribuição.

## Estrutura principal

- `frontend/`: interface gráfica PySide6 e tema visual
- `backend/`: API local, varredura, quarentena e integração com ClamAV
- `scripts/`: instalação, execução e serviços
- `assets/`: ícones e recursos gráficos

## Aviso

O código é fornecido para inspeção, testes e desenvolvimento. Faça backup
antes de usar quarentena/restauração. Não restaure um arquivo detectado como
ameaça a menos que tenha confirmado que se trata de um falso positivo.
