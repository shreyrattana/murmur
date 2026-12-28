"""The installer's last step: makes Murmur's icon and its shortcuts."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication  # noqa: E402

qt = QGuiApplication(sys.argv[:1])

from . import system  # noqa: E402
from .config import ICON_PATH  # noqa: E402
from .look import make_icon  # noqa: E402

make_icon().save(ICON_PATH, "ICO")
system.make_shortcut(system.start_menu_shortcut())
system.make_shortcut(system.desktop_shortcut())
