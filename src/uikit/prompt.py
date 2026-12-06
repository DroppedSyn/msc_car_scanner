"""Message boxes behind a small interface, so flows can be tested without dialogs."""

from typing import Protocol

from PySide6.QtWidgets import QMessageBox, QWidget


class Prompter(Protocol):
    def message(self, kind: str, title: str, text: str) -> None:
        """kind: 'info' | 'warning' | 'critical'."""

    def ask(self, title: str, text: str) -> bool:
        """Yes/No question; True for Yes."""


class QtPrompter:
    """QMessageBox-backed prompter."""

    def __init__(self, parent: QWidget | None = None) -> None:
        self.parent = parent

    def message(self, kind: str, title: str, text: str) -> None:
        """Show an information/warning/critical box."""
        box = {
            "info": QMessageBox.information,
            "warning": QMessageBox.warning,
            "critical": QMessageBox.critical,
        }.get(kind, QMessageBox.information)
        box(self.parent, title, text)

    def ask(self, title: str, text: str) -> bool:
        """Yes/No question (No is the default)."""
        answer = QMessageBox.question(
            self.parent, title, text, defaultButton=QMessageBox.StandardButton.No
        )
        return answer == QMessageBox.StandardButton.Yes


class RecordingPrompter:
    """Test double: records messages; answers questions from a queue (default: No)."""

    def __init__(self, answers: list[bool] | None = None) -> None:
        self.messages: list[tuple[str, str, str]] = []
        self.questions: list[tuple[str, str]] = []
        self.answers: list[bool] = list(answers or [])

    def message(self, kind: str, title: str, text: str) -> None:
        """Record a message."""
        self.messages.append((kind, title, text))

    def ask(self, title: str, text: str) -> bool:
        """Record the question and pop the next answer."""
        self.questions.append((title, text))
        return self.answers.pop(0) if self.answers else False
