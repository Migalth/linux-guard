# Spec file para construir um RPM do Linux Guard (Fedora, openSUSE, RHEL/CentOS derivados).
#
# NOTA DE TRANSPARÊNCIA: este arquivo segue a estrutura padrão de um .spec
# RPM e foi revisado com cuidado, mas não foi testado com "rpmbuild" de
# verdade (a ferramenta não está disponível no ambiente onde este projeto
# foi construído). Se encontrar algum ajuste necessário no seu sistema,
# por favor abra uma issue.
#
# Uso (em uma máquina com rpmbuild instalado):
#   rpmbuild -bb packaging/rpm/linuxguard.spec

Name:           linuxguard
Version:        1.0.0
Release:        1%{?dist}
Summary:        Antivírus com interface gráfica para Linux (motor ClamAV)

License:        MIT
URL:            https://github.com/example/linuxguard
BuildArch:      noarch

Requires:       python3 >= 3.9
Requires:       python3-pip
Requires:       clamav
Requires:       clamav-update

%description
Linux Guard orquestra o motor ClamAV por trás de uma API em Python (FastAPI)
e uma interface gráfica em Python (PySide6), com varredura rápida/completa/
personalizada, quarentena, ícone de bandeja e atualização automática de
assinaturas de vírus.

%prep
# Nada a preparar: os fontes são copiados diretamente pelo processo de build
# (veja scripts/build_rpm.sh, que popula %{_builddir} antes de chamar rpmbuild).

%build
# Projeto Python puro, nada para compilar.

%install
mkdir -p %{buildroot}/opt/linuxguard
cp -a %{_sourcedir}/linuxguard/. %{buildroot}/opt/linuxguard/

mkdir -p %{buildroot}%{_datadir}/applications
sed 's|__INSTALL_DIR__|/opt/linuxguard|g' %{_sourcedir}/linuxguard/linuxguard.desktop \
    > %{buildroot}%{_datadir}/applications/linuxguard.desktop
sed -i 's|Icon=.*|Icon=linuxguard|' %{buildroot}%{_datadir}/applications/linuxguard.desktop

mkdir -p %{buildroot}%{_datadir}/icons/hicolor/256x256/apps
cp %{_sourcedir}/linuxguard/assets/icon.png \
    %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/linuxguard.png

mkdir -p %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/linuxguard << 'EOF'
#!/bin/bash
exec /opt/linuxguard/scripts/run.sh "$@"
EOF
chmod +x %{buildroot}%{_bindir}/linuxguard
chmod +x %{buildroot}/opt/linuxguard/scripts/*.sh

%post
if [ ! -d /opt/linuxguard/.venv ]; then
    python3 -m venv /opt/linuxguard/.venv
fi
/opt/linuxguard/.venv/bin/pip install --upgrade pip --quiet
/opt/linuxguard/.venv/bin/pip install -r /opt/linuxguard/requirements.txt --quiet
update-desktop-database %{_datadir}/applications &>/dev/null || :
echo "Linux Guard instalado. Abra pelo menu de aplicativos ou rode: linuxguard"

%preun
echo "Nota: se você ativou 'Iniciar com o sistema', rode antes (como seu usuário normal, sem sudo):"
echo "  /opt/linuxguard/scripts/service_ctl.sh uninstall"

%postun
rm -rf /opt/linuxguard/.venv
update-desktop-database %{_datadir}/applications &>/dev/null || :

%files
/opt/linuxguard
%{_bindir}/linuxguard
%{_datadir}/applications/linuxguard.desktop
%{_datadir}/icons/hicolor/256x256/apps/linuxguard.png

%changelog
* Sun Sep 06 2026 Linux Guard Project <noreply@example.com> - 1.0.0-1
- Versão com serviço em segundo plano, ícone de bandeja, notificações,
  varredura rápida/completa/personalizada, histórico e configurações.
