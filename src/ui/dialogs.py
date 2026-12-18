"""
EdgeMind NPU - Small dialog helpers (translated buttons, consistent look).
"""

from typing import Optional

from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox, QWidget

from src.ui.i18n import tr


def confirm(parent: QWidget, title: str, text: str, yes_text: Optional[str] = None,
            danger: bool = False) -> bool:
    """Yes/No confirmation with translated button labels."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(yes_text or tr("common.yes"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(tr("common.cancel"), QMessageBox.ButtonRole.RejectRole)
    if danger:
        yes.setProperty("variant", "danger")
    box.setDefaultButton(box.buttons()[-1])
    box.exec()
    return box.clickedButton() is yes


def info(parent: QWidget, title: str, text: str, warning: bool = False):
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning if warning else QMessageBox.Icon.Information)
    box.setWindowTitle(title)
    box.setText(text)
    box.addButton(tr("common.ok"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def ask_text(parent: QWidget, title: str, label: str, value: str = "") -> Optional[str]:
    """Single-line text prompt with translated buttons. None if cancelled."""
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextValue(value)
    dlg.setTextEchoMode(QLineEdit.EchoMode.Normal)
    dlg.setOkButtonText(tr("common.ok"))
    dlg.setCancelButtonText(tr("common.cancel"))
    dlg.setMinimumWidth(380)
    if dlg.exec():
        return dlg.textValue()
    return None
