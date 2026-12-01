"""
Tema visual do Linux Guard.

Paleta inspirada na logo (escudo azul/verde-neon) e no mockup de referência
do produto: fundo quase preto, ciano vibrante como cor de ação primária,
verde-neon como cor de "proteção/sucesso", vermelho/âmbar para alertas.

Centralizar aqui evita cores mágicas espalhadas pelos widgets e facilita
qualquer ajuste futuro (ex: um modo claro) sem caçar hex codes no meio da
lógica de UI.
"""

# ---- Paleta base ----
BG_DARK = "#f4f7f5"          # fundo da janela
BG_PANEL = "#ffffff"         # painéis/cards
BG_PANEL_ALT = "#f7faf8"     # inputs, listas
BORDER = "#dce5df"           # bordas sutis
BORDER_SOFT = "#e8eee9"

TEXT_PRIMARY = "#18251e"
TEXT_SECONDARY = "#5f6d64"
TEXT_MUTED = "#89968d"

ACCENT_CYAN = "#0b9b68"       # ação primária (Iniciar Varredura, aba ativa)
ACCENT_CYAN_HOVER = "#087d55"
ACCENT_CYAN_SOFT = "#e3f4eb"  # fundo suave para destaques ciano

ACCENT_GREEN = "#20bd78"      # proteção ativa / sucesso / call-to-action forte
ACCENT_GREEN_HOVER = "#17a66a"
ACCENT_GREEN_DARK_BG = "#e5f6ec"  # badge "proteção ativa" (fundo escuro, texto neon)
ACCENT_GREEN_TEXT = "#087447"

ACCENT_AMBER = "#c88916"      # atenção / desatualizado
ACCENT_RED = "#d64545"        # ameaça / erro / exclusão definitiva
ACCENT_RED_SOFT = "#fff0ef"

RADIUS = 10
RADIUS_SMALL = 6


def qss() -> str:
    """QSS (stylesheet Qt) completo da aplicação principal."""
    return f"""
        QMainWindow {{ background-color: {BG_DARK}; }}
        QWidget {{
            background-color: {BG_DARK};
            color: {TEXT_PRIMARY};
            font-size: 13px;
        }}

        /* ---- Cabeçalho / cards ---- */
        QFrame#headerCard {{
            background-color: {BG_PANEL};
            border: 1px solid {BORDER};
            border-radius: {RADIUS}px;
        }}
        QLabel#headerEyebrow {{
            color: {ACCENT_CYAN};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 1px;
        }}
        QLabel#headerTitle {{
            color: {TEXT_PRIMARY};
            font-size: 19px;
            font-weight: 700;
        }}
        QLabel#headerSubtitle {{
            color: {TEXT_SECONDARY};
            font-size: 12px;
        }}
        QLabel#statusBadge {{
            background-color: {ACCENT_GREEN_DARK_BG};
            color: {ACCENT_GREEN_TEXT};
            border: 1px solid {ACCENT_GREEN};
            border-radius: {RADIUS_SMALL}px;
            padding: 8px 16px;
            font-weight: 700;
            font-size: 12px;
        }}
        QLabel#statusBadgeAlert {{
            background-color: {ACCENT_RED_SOFT};
            color: {ACCENT_RED};
            border: 1px solid {ACCENT_RED};
            border-radius: {RADIUS_SMALL}px;
            padding: 8px 16px;
            font-weight: 700;
            font-size: 12px;
        }}
        QLabel#logoBadge {{
            background-color: #ffffff;
            border: 1px solid {BORDER};
            border-radius: 10px;
        }}

        /* ---- Abas ---- */
        QTabWidget::pane {{
            border: 1px solid {BORDER};
            border-radius: {RADIUS}px;
            top: -1px;
        }}
        QTabBar::tab {{
            background: {BG_PANEL};
            color: {TEXT_SECONDARY};
            padding: 9px 18px;
            margin-right: 2px;
            border-top-left-radius: {RADIUS_SMALL}px;
            border-top-right-radius: {RADIUS_SMALL}px;
            font-weight: 600;
        }}
        QTabBar::tab:selected {{
            background: {ACCENT_CYAN};
            color: #ffffff;
        }}
        QTabBar::tab:hover:!selected {{
            background: {BORDER};
            color: {TEXT_PRIMARY};
        }}

        /* ---- Botões ---- */
        QPushButton {{
            background-color: {BG_PANEL_ALT};
            border: 1px solid {BORDER};
            border-radius: {RADIUS_SMALL}px;
            padding: 9px 16px;
            color: {TEXT_PRIMARY};
        }}
        QPushButton:hover {{ background-color: {BORDER}; }}
        QPushButton:disabled {{ color: {TEXT_MUTED}; }}

        /* Botão primário: ação principal de cada tela (ciano vibrante) */
        QPushButton#primaryButton {{
            background-color: {ACCENT_CYAN};
            color: #ffffff;
            border: none;
            font-weight: 700;
        }}
        QPushButton#primaryButton:hover {{ background-color: {ACCENT_CYAN_HOVER}; }}
        QPushButton#primaryButton:disabled {{ background-color: {BORDER}; color: {TEXT_MUTED}; }}

        /* Botão de destaque forte (verde-neon): proteção em tempo real etc. */
        QPushButton#accentButton {{
            background-color: {ACCENT_GREEN};
            color: #ffffff;
            border: none;
            font-weight: 700;
        }}
        QPushButton#accentButton:hover {{ background-color: {ACCENT_GREEN_HOVER}; }}
        QPushButton#accentButton:checked {{
            background-color: {ACCENT_GREEN};
            color: #ffffff;
        }}

        /* Botão perigoso: exclusão definitiva de quarentena */
        QPushButton#dangerButton {{
            background-color: transparent;
            color: {ACCENT_RED};
            border: 1px solid {ACCENT_RED};
        }}
        QPushButton#dangerButton:hover {{ background-color: {ACCENT_RED_SOFT}; }}

        /* ---- Inputs e listas ---- */
        QLineEdit, QListWidget, QTextEdit, QComboBox {{
            background-color: {BG_PANEL_ALT};
            border: 1px solid {BORDER};
            border-radius: {RADIUS_SMALL}px;
            padding: 7px;
            selection-background-color: {ACCENT_CYAN};
            selection-color: #ffffff;
        }}
        QLineEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT_CYAN}; }}
        QListWidget::item {{ padding: 6px 4px; border-radius: 4px; }}
        QListWidget::item:selected {{ background-color: {ACCENT_CYAN_SOFT}; color: {TEXT_PRIMARY}; }}

        QRadioButton::indicator, QCheckBox::indicator {{
            width: 15px; height: 15px;
        }}
        QRadioButton::indicator:checked {{
            background-color: {ACCENT_CYAN};
            border: 2px solid {ACCENT_CYAN};
            border-radius: 8px;
        }}
        QCheckBox::indicator:checked {{
            background-color: {ACCENT_GREEN};
            border: 2px solid {ACCENT_GREEN};
            border-radius: 3px;
        }}
        QRadioButton::indicator:unchecked, QCheckBox::indicator:unchecked {{
            background-color: transparent;
            border: 2px solid {TEXT_MUTED};
            border-radius: 3px;
        }}

        /* ---- Barra de progresso ---- */
        QProgressBar {{
            border: 1px solid {BORDER};
            border-radius: {RADIUS_SMALL}px;
            text-align: center;
            background-color: {BG_PANEL_ALT};
            min-height: 18px;
        }}
        QProgressBar::chunk {{
            background-color: {ACCENT_CYAN};
            border-radius: {RADIUS_SMALL}px;
        }}

        /* ---- Diversos ---- */
        QStatusBar {{ color: {TEXT_SECONDARY}; }}
        QFrame#hr {{ background-color: {BORDER}; max-height: 1px; }}
    """
