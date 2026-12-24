"""Qt style sheets used by the main window."""

from phone_directory.config import Colors as C

PROGRESS_BAR = f"""
    QProgressBar {{ border: none; background-color: {C.SURFACE}; border-radius: 2px; }}
    QProgressBar::chunk {{ background-color: {C.PRIMARY}; border-radius: 2px; }}
"""

EMPTY_TITLE = f"color: {C.TEXT_DARK}; font-size: 20px; font-weight: bold;"
EMPTY_HINT = f"color: {C.MUTED_TEXT}; font-size: 15px;"

SPLASH_TITLE = f"color: {C.PRIMARY}; font-size: 24px; font-weight: bold; margin: 12px 0;"

SPLASH_MESSAGE = f"color: {C.PRIMARY}; font-size: 14px; padding: 10px;"

FOOTER = f"""
    QLabel {{
        background-color: {C.SURFACE_LIGHT};
        color: {C.MUTED_TEXT};
        font-size: 16px;
        border-radius: 10px;
        padding: 8px;
        margin: 5px 0px;
    }}
"""

TITLE_TEXT = f"color: {C.TEXT_DARK}; font-weight: bold; font-size: 16px;"

_TITLE_BUTTON = """
    QPushButton {{
        font-family: "Segoe UI";
        background-color: {bg};
        color: {fg};
        border: none;
        border-radius: 5px;
        font-size: 13px;
    }}
    QPushButton:hover {{ background-color: {hover}; }}
    QPushButton:focus {{ border: 2px solid {focus}; }}
"""

MINIMIZE_BUTTON = _TITLE_BUTTON.format(
    bg=C.SURFACE_BUTTON, fg=C.MUTED_TEXT, hover=C.SURFACE, focus=C.TEXT_DARK
)
CLOSE_BUTTON = _TITLE_BUTTON.format(
    bg=C.PRIMARY, fg="white", hover=C.PRIMARY_HOVER, focus=C.TEXT_DARK
)

SEARCH_FRAME = f"""
    QFrame {{ background-color: {C.SURFACE}; border-radius: 20px; padding: 5px; }}
"""

SEARCH_INPUT = f"""
    QLineEdit:focus {{ border: 2px solid {C.PRIMARY}; }}
    QLineEdit {{
        border: none;
        border-radius: 15px;
        padding: 0px 8px;  /* no vertical padding: it clips Arabic letters */
        font-size: 18px;
        background-color: white;
        color: black;
    }}
"""

RESULTS_TREE = f"""
    QTreeWidget {{
        background-color: white;
        color: {C.TEXT_DARK};
        font-size: 18px;
        border-radius: 15px;
        border: 2px solid {C.SURFACE};
        padding: 5px;
        outline: none;
    }}
    QTreeWidget::item {{ height: 35px; padding: 5px; border-bottom: 1px solid {C.BACKGROUND}; }}
    QTreeWidget:focus {{ border: 2px solid {C.PRIMARY}; }}
    QTreeWidget::item:hover, QTreeWidget::item:selected {{
        background-color: {C.PRIMARY};
        color: white;
    }}
    QTreeWidget QScrollBar:vertical {{
        background: #ffffff; width: 8px; border: none; margin-top: 5px; margin-bottom: 5px;
    }}
    QTreeWidget QScrollBar::handle:vertical {{
        background: {C.MUTED}; min-height: 20px; border-radius: 4px;
    }}
    QTreeWidget QScrollBar::handle:vertical:hover {{ background: {C.PRIMARY}; }}
    QTreeWidget QScrollBar::add-line:vertical,
    QTreeWidget QScrollBar::sub-line:vertical {{ background: none; height: 0px; }}
    QTreeWidget QScrollBar::add-page:vertical,
    QTreeWidget QScrollBar::sub-page:vertical {{ background: transparent; }}
"""

HEADING = f"color: {C.TEXT_DARK}; font-size: 18px; font-weight: bold;"
DIALOG_TEXT = f"color: {C.TEXT_DARK}; font-size: 14px;"
DIALOG_KEY = f"color: {C.TEXT_DARK}; font-size: 14px; font-weight: bold;"
DIALOG_LIST = f"""
    QListWidget {{
        background-color: white; color: {C.TEXT_DARK}; font-size: 14px;
        border: 1px solid {C.SURFACE}; border-radius: 6px; padding: 4px;
    }}
"""

_DIALOG_BUTTON = """
    QPushButton {{
        background-color: {bg}; color: {fg}; font-size: 14px;
        border: 2px solid {bg}; border-radius: 6px; padding: 6px 16px;
    }}
    QPushButton:hover {{ background-color: {hover}; }}
    QPushButton:focus {{ border: 2px solid {focus}; }}
"""
PRIMARY_BUTTON = _DIALOG_BUTTON.format(
    bg=C.PRIMARY, fg="white", hover=C.PRIMARY_HOVER, focus=C.TEXT_DARK
)
SECONDARY_BUTTON = _DIALOG_BUTTON.format(
    bg=C.SURFACE, fg=C.TEXT_DARK, hover=C.SURFACE_BUTTON, focus=C.TEXT_DARK
)

MENU = f"""
    QMenu {{
        background-color: white; color: {C.TEXT_DARK}; font-size: 15px;
        border: 1px solid {C.SURFACE_BUTTON}; padding: 4px;
    }}
    QMenu::item {{ padding: 6px 24px 6px 12px; }}
    QMenu::item:selected {{ background-color: {C.PRIMARY}; color: white; }}
    QMenu::item:disabled {{ color: {C.PLACEHOLDER}; background-color: white; }}
    QMenu::separator {{ height: 1px; background: {C.SURFACE}; margin: 4px 8px; }}
"""
