"""
iViewer — trình xem ảnh & đọc manga
UI: shadcn/ui (zinc, dark) + Apple-like minimalism — không emoji, icon vẽ bằng SVG nét mảnh.

Phím tắt
    ← / A, → / D   Ảnh trước / sau          (Xem đơn)
    Space          Ảnh sau / cuộn 1 trang    (Shift+Space: ngược lại)
    M              Đổi chế độ Xem đơn <-> Đọc manga
    1 / 2          Phóng to / thu nhỏ        0: vừa khung
    Home / End     Đầu / cuối
    [ / ]          Thư mục (chapter) trước / sau
    F / F11, Esc   Toàn màn hình
    Ctrl+O         Mở ảnh        Ctrl+Shift+O  Mở thư mục
Chuột
    Lăn chuột = zoom (Xem đơn) | Ctrl+lăn = đổi độ rộng trang (Manga)
    Click đúp = vừa khung <-> 100% | Kéo chuột để di chuyển
"""
import os
import sys
import ctypes
from collections import OrderedDict
from pathlib import Path

from natsort import natsorted, ns

from PySide6.QtCore import (
    Qt, QPoint, QRectF, QObject, QRunnable, QThreadPool, Signal, QSize, QByteArray, QTimer,
    QSettings, QPropertyAnimation, QEasingCurve, QEvent,
)
from PySide6.QtGui import (
    QPixmap, QImage, QImageReader, QPainter, QIcon, QColor, QKeySequence,
    QShortcut, QPalette, QPen,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QStackedWidget, QScrollArea, QGraphicsView, QGraphicsScene,
    QGraphicsPixmapItem, QFileDialog, QFrame, QSizePolicy, QButtonGroup,
    QGridLayout,
)

APP_NAME = "iViewer"
SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}

# ── Theme ───────────────────────────────────────────────────────────────────
FONT_STACK = "'Segoe UI Variable Text', 'Segoe UI', 'SF Pro Text', 'Inter', sans-serif"


def _theme(name, dark, bg, card, border, border_hi, fg, muted, disabled, primary, primary_fg,
           seg_on=None, seg_on_fg=None, page=None):
    return dict(
        name=name, dark=dark, bg=bg, card=card, border=border, border_hi=border_hi,
        accent=border,                      # nền khi hover
        fg=fg, muted=muted, disabled=disabled, primary=primary, primary_fg=primary_fg,
        seg_on=seg_on or primary, seg_on_fg=seg_on_fg or primary_fg, page=page or card,
    )


THEMES = {
    "zinc": _theme("Đen", True, "#09090b", "#18181b", "#27272a", "#3f3f46", "#fafafa", "#a1a1aa",
                   "#52525b", "#fafafa", "#18181b", seg_on="#3f3f46", seg_on_fg="#fafafa", page="#111113"),
    "blue": _theme("Xanh dương", True, "#0a0f1a", "#111827", "#1f2937", "#374151", "#f9fafb", "#9ca3af",
                   "#4b5563", "#3b82f6", "#ffffff"),
    "violet": _theme("Tím", True, "#0d0b14", "#16131f", "#251f33", "#3a3150", "#faf5ff", "#a79bbf",
                     "#5b5170", "#8b5cf6", "#ffffff"),
    "rose": _theme("Hồng", True, "#0f0809", "#1a1012", "#2c1a1e", "#45272d", "#fff1f2", "#b59ba0",
                   "#6b5257", "#f43f5e", "#ffffff"),
    "green": _theme("Xanh lá", True, "#07100b", "#0f1a13", "#1a2b20", "#284234", "#f0fdf4", "#92b3a0",
                    "#4a6657", "#22c55e", "#052e16"),
    "orange": _theme("Cam", True, "#100a05", "#1b130b", "#2e2012", "#473219", "#fff7ed", "#b8a28a",
                     "#6e5a44", "#f97316", "#1c0a00"),
    "light": _theme("Sáng", False, "#ffffff", "#f4f4f5", "#e4e4e7", "#d4d4d8", "#09090b", "#71717a",
                    "#a1a1aa", "#18181b", "#fafafa", seg_on="#ffffff", seg_on_fg="#09090b", page="#f4f4f5"),
}
DEFAULT_THEME = "zinc"
T = dict(THEMES[DEFAULT_THEME])     # theme đang dùng — được cập nhật tại chỗ khi đổi theme


def _shade(hex_color, amount=1.0):
    """Màu hover/pressed của nút chính: tối đi nếu nền sáng, sáng lên nếu nền tối."""
    c = QColor(hex_color)
    return (c.darker(100 + int(8 * amount)) if c.lightness() > 90 else c.lighter(100 + int(18 * amount))).name()


QSS_TEMPLATE = """
* {{ font-family: {FONT_STACK}; font-size: 13px; }}
QLabel {{ background: transparent; color: {FG}; }}
QWidget#root {{ background: {BG}; }}

QFrame#toolbar {{ background: {BG}; border: none; border-bottom: 1px solid {BORDER}; }}

QLabel#title   {{ color: {FG};    font-weight: 500; }}
QLabel#muted   {{ color: {MUTED}; }}
QLabel#counter {{ color: {MUTED}; }}
QLabel#hint    {{ color: {DISABLED}; font-size: 12px; }}
QLabel#popTitle {{ color: {FG}; font-weight: 600; }}

QPushButton {{
    background: transparent; color: {FG}; border: none; border-radius: 6px;
    padding: 0 12px; min-height: 32px; max-height: 32px; font-weight: 500;
}}
QPushButton:hover    {{ background: {ACCENT}; }}
QPushButton:pressed  {{ background: {BORDER_HI}; }}
QPushButton:disabled {{ color: {DISABLED}; background: transparent; }}
QPushButton:focus    {{ outline: none; }}

QPushButton#outline {{ border: 1px solid {BORDER}; }}
QPushButton#icon    {{ padding: 0; min-width: 32px; max-width: 32px; }}

QPushButton#primary {{ background: {PRIMARY}; color: {PRIMARY_FG}; }}
QPushButton#primary:hover   {{ background: {PRIMARY_HOVER}; }}
QPushButton#primary:pressed {{ background: {PRIMARY_PRESS}; }}

QFrame#segment {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; }}
QFrame#segment QPushButton {{
    min-height: 24px; max-height: 24px; padding: 0 12px; border-radius: 6px;
    color: {MUTED}; background: transparent;
}}
QFrame#segment QPushButton:hover   {{ color: {FG}; background: transparent; }}
QFrame#segment QPushButton:checked {{ color: {SEG_ON_FG}; background: {SEG_ON}; }}

QFrame#dropzone {{ background: transparent; border: 1px dashed {BORDER_HI}; border-radius: 16px; }}

QFrame#popoverCard {{ background: {CARD}; border: 1px solid {BORDER_HI}; border-radius: 12px; }}
QPushButton#swatch {{
    border: 1px solid {BORDER}; border-radius: 8px; padding: 0 10px;
    min-height: 36px; max-height: 36px; text-align: left; color: {MUTED};
}}
QPushButton#swatch:hover   {{ background: {ACCENT}; color: {FG}; }}
QPushButton#swatch:checked {{ border: 1px solid {PRIMARY}; color: {FG}; background: transparent; }}

QLabel#toast {{
    background: {CARD}; color: {FG}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 8px 14px;
}}
QToolTip {{
    background: {CARD}; color: {FG}; border: 1px solid {BORDER};
    border-radius: 6px; padding: 4px 8px;
}}

QScrollArea {{ background: {BG}; border: none; }}
QWidget#mangaContainer {{ background: {BG}; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {BORDER_HI}; border-radius: 3px; min-height: 40px; margin: 2px 3px;
}}
QScrollBar::handle:vertical:hover {{ background: {DISABLED}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


def build_qss():
    t = T
    return QSS_TEMPLATE.format(
        FONT_STACK=FONT_STACK, BG=t["bg"], CARD=t["card"], BORDER=t["border"], BORDER_HI=t["border_hi"],
        ACCENT=t["accent"], FG=t["fg"], MUTED=t["muted"], DISABLED=t["disabled"],
        PRIMARY=t["primary"], PRIMARY_FG=t["primary_fg"],
        PRIMARY_HOVER=_shade(t["primary"]), PRIMARY_PRESS=_shade(t["primary"], 2),
        SEG_ON=t["seg_on"], SEG_ON_FG=t["seg_on_fg"],
    )


def make_palette():
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: T["bg"], QPalette.ColorRole.WindowText: T["fg"],
        QPalette.ColorRole.Base: T["card"], QPalette.ColorRole.AlternateBase: T["bg"],
        QPalette.ColorRole.Text: T["fg"], QPalette.ColorRole.Button: T["accent"],
        QPalette.ColorRole.ButtonText: T["fg"], QPalette.ColorRole.ToolTipBase: T["card"],
        QPalette.ColorRole.ToolTipText: T["fg"], QPalette.ColorRole.Highlight: T["primary"],
        QPalette.ColorRole.HighlightedText: T["primary_fg"], QPalette.ColorRole.PlaceholderText: T["muted"],
    }
    for role, color in roles.items():
        p.setColor(role, QColor(color))
    return p


def _hex_bgr(h):
    return (int(h[5:7], 16) << 16) | (int(h[3:5], 16) << 8) | int(h[1:3], 16)


# ── Icon SVG (phong cách Lucide: nét 2px, bo tròn) ──────────────────────────
ICONS = {
    "folder": '<path d="m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2"/>',
    "left": '<path d="m15 18-6-6 6-6"/>',
    "right": '<path d="m9 18 6-6-6-6"/>',
    "expand": '<path d="M8 3H5a2 2 0 0 0-2 2v3"/><path d="M21 8V5a2 2 0 0 0-2-2h-3"/><path d="M3 16v3a2 2 0 0 0 2 2h3"/><path d="M16 21h3a2 2 0 0 0 2-2v-3"/>',
    "shrink": '<path d="M8 3v3a2 2 0 0 1-2 2H3"/><path d="M21 8h-3a2 2 0 0 1-2-2V3"/><path d="M3 16h3a2 2 0 0 1 2 2v3"/><path d="M16 21v-3a2 2 0 0 1 2-2h3"/>',
    "settings": '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
    "image": '<rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
}


def svg_pixmap(name, color, size=24, scale=4, stroke=1.9):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
        f'stroke-linejoin="round">{ICONS[name]}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def make_icon(name):
    icon = QIcon()
    icon.addPixmap(svg_pixmap(name, T["fg"]), QIcon.Mode.Normal)
    icon.addPixmap(svg_pixmap(name, T["disabled"]), QIcon.Mode.Disabled)
    return icon


def resource_path(relative_path):
    """Đường dẫn tài nguyên (chạy dev hoặc khi đóng gói .exe)"""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


def collect_images(folder: Path):
    """Quét ảnh trong thư mục, sắp xếp natural (1, 2, ..., 10)."""
    try:
        with os.scandir(folder) as it:
            files = [
                Path(e.path) for e in it
                if Path(e.name).suffix.lower() in SUPPORTED_EXTS and e.is_file()
            ]
    except OSError:
        return []
    return natsorted(files, key=lambda p: p.name, alg=ns.IGNORECASE)


def read_image(path, max_width=0):
    """Đọc ảnh (tự xoay theo EXIF); nếu max_width > 0 thì giải mã thẳng ở kích thước nhỏ để tiết kiệm RAM."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    if max_width > 0:
        size = reader.size()
        if size.isValid() and size.width() > max_width:
            reader.setScaledSize(QSize(max_width, round(size.height() * max_width / size.width())))
    img = reader.read()
    if not img.isNull() and 0 < max_width < img.width():
        img = img.scaledToWidth(max_width, Qt.TransformationMode.SmoothTransformation)
    return img


# ── Nạp ảnh nền (thread pool) ───────────────────────────────────────────────
class _ImageTask(QRunnable):
    def __init__(self, loader, key, path, max_width, is_stale):
        super().__init__()
        self.loader, self.key, self.path = loader, key, path
        self.max_width, self.is_stale = max_width, is_stale

    def run(self):
        if self.is_stale and self.is_stale():
            return
        img = read_image(self.path, self.max_width)
        try:
            self.loader.loaded.emit(self.key, img)
        except RuntimeError:  # loader đã bị huỷ khi đóng app
            pass


class ImageLoader(QObject):
    loaded = Signal(object, QImage)

    def __init__(self, threads=3):
        super().__init__()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(threads)

    def request(self, key, path, max_width=0, priority=0, is_stale=None):
        self.pool.start(_ImageTask(self, key, path, max_width, is_stale), priority)

    def clear(self):
        self.pool.clear()

    def shutdown(self):
        self.pool.clear()
        self.pool.waitForDone(3000)


class _SizeSignals(QObject):
    done = Signal(int, list)


class _SizeTask(QRunnable):
    """Đọc nhanh kích thước (chỉ header) của toàn bộ ảnh để dựng khung trang đúng tỉ lệ -> thanh cuộn không bị nhảy."""
    def __init__(self, gen, paths, signals, is_stale):
        super().__init__()
        self.gen, self.paths, self.signals, self.is_stale = gen, paths, signals, is_stale

    def run(self):
        out = []
        for i, p in enumerate(self.paths):
            if i % 32 == 0 and self.is_stale():
                return
            r = QImageReader(str(p))
            r.setAutoTransform(True)
            s = r.size()
            out.append((s.width(), s.height()) if s.isValid() and s.width() > 0 else None)
        try:
            self.signals.done.emit(self.gen, out)
        except RuntimeError:
            pass


class PixmapCache:
    """LRU cache nhỏ cho chế độ Xem đơn."""
    def __init__(self, capacity=8):
        self.capacity = capacity
        self._d = OrderedDict()

    def get(self, key):
        pm = self._d.get(key)
        if pm is not None:
            self._d.move_to_end(key)
        return pm

    def put(self, key, pm):
        self._d[key] = pm
        self._d.move_to_end(key)
        while len(self._d) > self.capacity:
            self._d.popitem(last=False)

    def clear(self):
        self._d.clear()


# ── Widgets nhỏ ─────────────────────────────────────────────────────────────
class ElidedLabel(QLabel):
    """Label tự cắt chữ bằng '…' ở giữa khi hết chỗ (tên file dài không đẩy vỡ toolbar)."""
    def __init__(self, text=""):
        super().__init__()
        self._full = text
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_full_text(self, text):
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideMiddle, max(0, self.width())))


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text, ms=1800):
        self.setText(text)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start(ms)

    def reposition(self):
        p = self.parentWidget()
        if p:
            self.move((p.width() - self.width()) // 2, p.height() - self.height() - 28)


def swatch_pixmap(t, size=20, scale=4):
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(scale, scale)
    p.setBrush(QColor(t["bg"]))
    p.setPen(QPen(QColor(t["border_hi"]), 1.4))
    p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(t["primary"]))
    p.drawEllipse(QRectF(size / 2 - 4.5, size / 2 - 4.5, 9, 9))
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


class ThemePopover(QFrame):
    """Hộp chọn màu giao diện: bấm là đổi ngay (xem trước trực tiếp)."""
    chosen = Signal(str)

    def __init__(self, parent, current):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("popoverCard")
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        title = QLabel("Màu giao diện")
        title.setObjectName("popTitle")
        lay.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(6)
        self._buttons = {}
        for i, (key, t) in enumerate(THEMES.items()):
            b = QPushButton("  " + t["name"])
            b.setObjectName("swatch")
            b.setCheckable(True)
            b.setChecked(key == current)
            b.setIcon(QIcon(swatch_pixmap(t)))
            b.setIconSize(QSize(20, 20))
            b.setFixedWidth(140)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            grid.addWidget(b, i // 2, i % 2)
            self._buttons[key] = b
        lay.addLayout(grid)

    def _pick(self, key):
        for k, b in self._buttons.items():
            b.setChecked(k == key)
        self.chosen.emit(key)


class EmptyState(QWidget):
    open_clicked = Signal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("dropzone")
        card.setFixedSize(440, 280)
        lay = QVBoxLayout(card)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(6)

        icon = self.icon_lbl = QLabel()
        icon.setPixmap(svg_pixmap("image", T["muted"], size=36, stroke=1.5))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Chưa có ảnh nào")
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel("Kéo thả ảnh hoặc thư mục vào đây để bắt đầu.")
        sub.setObjectName("muted")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)

        btn = QPushButton("Chọn ảnh")
        btn.setObjectName("primary")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.open_clicked)

        hint = QLabel("Ctrl+O mở ảnh   ·   M đổi chế độ   ·   F11 toàn màn hình")
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lay.addWidget(icon)
        lay.addSpacing(6)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(14)
        lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addSpacing(14)
        lay.addWidget(hint)
        outer.addWidget(card)

    def refresh_theme(self):
        self.icon_lbl.setPixmap(svg_pixmap("image", T["muted"], size=36, stroke=1.5))


# ── Chế độ Xem đơn ──────────────────────────────────────────────────────────
class PhotoView(QGraphicsView):
    """Zoom mượt bằng chuột, kéo để pan, click đúp: vừa khung <-> 100%."""
    zoom_changed = Signal(float)
    MIN_SCALE, MAX_SCALE = 0.02, 40.0

    def __init__(self):
        super().__init__()
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._item = QGraphicsPixmapItem()
        self._item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self._item)

        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.apply_theme()
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        # Để main window nhận sự kiện kéo-thả file
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)
        self._fit = True

    # -- API
    def apply_theme(self):
        self.setBackgroundBrush(QColor(T["bg"]))

    def set_pixmap(self, pm):
        self._item.setPixmap(pm)
        self._scene.setSceneRect(self._item.boundingRect())
        self.fit()

    def has_image(self):
        return not self._item.pixmap().isNull()

    def fit(self):
        if not self.has_image():
            return
        self._fit = True
        self._set_scale(self._fit_scale())
        self.centerOn(self._item)

    def zoom_step(self, factor):
        """Zoom bằng phím: lấy tâm khung nhìn làm mốc."""
        if not self.has_image():
            return
        old = self.transformationAnchor()
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self._zoom_by(factor)
        self.setTransformationAnchor(old)

    # -- internals
    def _fit_scale(self):
        pm = self._item.pixmap()
        vp = self.viewport().size()
        return min(vp.width() / pm.width(), vp.height() / pm.height())

    def _current_scale(self):
        return self.transform().m11()

    def _set_scale(self, s):
        self.resetTransform()
        self.scale(s, s)
        self.zoom_changed.emit(s)

    def _zoom_by(self, factor):
        cur = self._current_scale()
        new = max(self.MIN_SCALE, min(self.MAX_SCALE, cur * factor))
        if new <= self._fit_scale() * 1.001:     # zoom nhỏ hơn "vừa khung" -> dính lại vừa khung
            self.fit()
            return
        self._fit = False
        self.scale(new / cur, new / cur)
        self.zoom_changed.emit(new)

    # -- events
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fit:
            self.fit()

    def wheelEvent(self, e):
        if not self.has_image():
            return
        self._zoom_by(1.0015 ** e.angleDelta().y())
        e.accept()

    def mouseDoubleClickEvent(self, e):
        if not self.has_image():
            return
        if self._fit and self._fit_scale() < 1.0:
            self._fit = False
            self._zoom_by(1.0 / self._current_scale())   # -> 100% quanh vị trí con trỏ
        else:
            self.fit()
        e.accept()


# ── Chế độ Đọc manga ────────────────────────────────────────────────────────
class MangaPage(QWidget):
    """Một trang: giữ đúng tỉ lệ ngay cả khi chưa nạp ảnh; ảnh chỉ nằm trong RAM khi đang gần vùng nhìn thấy."""
    def __init__(self, index):
        super().__init__()
        self.index = index
        self.aspect = 1.45          # cao / rộng
        self.state = "idle"         # idle | loading | loaded | error
        self._pm = None
        self._scaled = None
        self._scaled_key = None

    def set_width(self, w):
        self.setFixedSize(w, max(1, round(w * self.aspect)))
        self._scaled = None

    def set_image(self, img):
        """Trả về True nếu tỉ lệ khung thay đổi (cần relayout)."""
        self._scaled = None
        if img.isNull():
            self._pm, self.state = None, "error"
            self.update()
            return False
        self._pm = QPixmap.fromImage(img)
        self.state = "loaded"
        new_aspect = img.height() / img.width()
        changed = abs(new_aspect - self.aspect) > 0.002
        self.aspect = new_aspect
        self.update()
        return changed

    def clear_image(self):
        self._pm = self._scaled = None
        self.state = "idle"
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        r = self.rect()
        if self._pm is None:
            p.fillRect(r, QColor(T["page"]))
            p.setPen(QColor(T["disabled"]))
            msg = "Không thể mở ảnh" if self.state == "error" else str(self.index + 1)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, msg)
            return
        dpr = self.devicePixelRatioF()
        key = (r.width(), r.height(), dpr)
        if self._scaled_key != key or self._scaled is None:
            self._scaled = self._pm.scaled(
                QSize(round(r.width() * dpr), round(r.height() * dpr)),
                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._scaled.setDevicePixelRatio(dpr)
            self._scaled_key = key
        p.drawPixmap(0, 0, self._scaled)


class MangaView(QScrollArea):
    """Cuộn dọc kiểu webtoon: nạp lười (lazy), tự giải phóng trang xa, giữ vị trí khi đổi kích thước."""
    page_changed = Signal(int)
    GAP = 8
    DECODE_WIDTH = 1600

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.container = QWidget()
        self.container.setObjectName("mangaContainer")
        self._layout = QVBoxLayout(self.container)
        self._layout.setContentsMargins(0, 16, 0, 48)
        self._layout.setSpacing(self.GAP)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.setWidget(self.container)

        self.bar = self.verticalScrollBar()
        self.bar.setSingleStep(90)
        self.bar.valueChanged.connect(self._on_scroll)

        self.pages = []
        self._paths = []
        self._gen = 0
        self._ready = False
        self._anchoring = False
        self._anchor_token = 0
        self._current = 0
        self._pending_start = 0
        self._pref_width = 900
        self._width = 0
        self._drag_y = None

        self.loader = ImageLoader(3)
        self.loader.loaded.connect(self._on_loaded)
        self._size_signals = _SizeSignals()
        self._size_signals.done.connect(self._on_sizes)

        self._refresh_timer = QTimer(self, singleShot=True, interval=50)
        self._refresh_timer.timeout.connect(self._refresh_window)

        self._anim = QPropertyAnimation(self.bar, b"value", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    # -- public
    def set_paths(self, paths, start_index=0):
        self._gen += 1
        gen = self._gen
        self.loader.clear()
        self._anim.stop()
        self._ready = False
        self._paths = list(paths)
        self._pending_start = max(0, min(start_index, len(paths) - 1))
        self._current = self._pending_start

        for pg in self.pages:
            self._layout.removeWidget(pg)
            pg.deleteLater()
        self.pages = []
        self._width = self._target_width()
        for i in range(len(paths)):
            pg = MangaPage(i)
            pg.set_width(self._width)
            self._layout.addWidget(pg)
            self.pages.append(pg)
        self.bar.setValue(0)

        QThreadPool.globalInstance().start(
            _SizeTask(gen, self._paths, self._size_signals, lambda: gen != self._gen))

    def current_page(self):
        return self._current

    def scroll_to_page(self, idx, animate=False):
        if not self.pages:
            return
        idx = max(0, min(idx, len(self.pages) - 1))
        target = self.pages[idx].y() - self.GAP
        if animate:
            self.smooth_scroll_to(target)
        else:
            self.bar.setValue(target)
        self._set_current(idx)

    def smooth_scroll_to(self, target):
        self._anim.stop()
        self._anim.setStartValue(self.bar.value())
        self._anim.setEndValue(max(0, min(self.bar.maximum(), int(target))))
        self._anim.start()

    def scroll_page(self, direction):
        base = self._anim.endValue() if self._anim.state() == QPropertyAnimation.State.Running else self.bar.value()
        self.smooth_scroll_to(base + direction * self.viewport().height() * 0.9)

    def shutdown(self):
        self._gen += 1
        self.loader.shutdown()

    # -- layout
    def _target_width(self):
        return max(240, min(self._pref_width, self.viewport().width()))

    def _apply_width(self):
        w = self._target_width()
        if w == self._width or not self.pages:
            self._width = w
            return

        def change():
            self._width = w
            for pg in self.pages:
                pg.set_width(w)
        self._keep_anchor(change)

    def _keep_anchor(self, change):
        """Thực hiện thay đổi layout nhưng giữ nguyên trang đang đọc (và độ lệch bên trong trang) ở đúng chỗ."""
        if not self._ready or not self.pages:
            change()
            return
        idx = min(self._current, len(self.pages) - 1)
        offset = self.bar.value() - self.pages[idx].y()
        gen = self._gen
        self._anchoring = True
        self._anchor_token += 1
        token = self._anchor_token
        change()

        def restore():
            if token != self._anchor_token:
                return
            if gen == self._gen and idx < len(self.pages):
                self.bar.setValue(self.pages[idx].y() + offset)
            self._anchoring = False
            self._schedule_refresh()
        QTimer.singleShot(30, restore)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply_width()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.adjust_width(40 if e.angleDelta().y() > 0 else -40)
            e.accept()
            return
        super().wheelEvent(e)

    def adjust_width(self, step):
        self._pref_width = max(300, min(2400, self._pref_width + step))
        self._apply_width()

    # -- kéo chuột để cuộn
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._anim.stop()
            self._drag_y, self._drag_val = e.position().y(), self.bar.value()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_y is not None:
            self.bar.setValue(int(self._drag_val - (e.position().y() - self._drag_y)))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_y = None
        self.viewport().unsetCursor()
        super().mouseReleaseEvent(e)

    # -- nạp lười
    def _on_sizes(self, gen, sizes):
        if gen != self._gen:
            return
        for pg, s in zip(self.pages, sizes):
            if s:
                pg.aspect = s[1] / s[0]
                pg.set_width(self._width)
        start = self._pending_start

        def finish():
            if gen != self._gen:
                return
            self._ready = True
            self.scroll_to_page(start)
            self._refresh_window()
        QTimer.singleShot(40, finish)

    def _set_current(self, idx):
        changed = idx != self._current
        self._current = idx
        if changed:
            self.page_changed.emit(idx)

    def _on_scroll(self, _):
        if not self._ready or self._anchoring or not self.pages:
            return
        probe = self.bar.value() + self.viewport().height() * 0.35
        for pg in self.pages:
            if pg.y() + pg.height() + self.GAP / 2 > probe:
                self._set_current(pg.index)
                break
        self._schedule_refresh()

    def _schedule_refresh(self):
        self._refresh_timer.start()

    def _visible_range(self):
        top = self.bar.value()
        bottom = top + self.viewport().height()
        first = last = None
        for pg in self.pages:
            if pg.y() + pg.height() < top:
                continue
            if pg.y() > bottom:
                break
            first = pg.index if first is None else first
            last = pg.index
        if first is None:
            first = last = self._current
        return first, last

    def _refresh_window(self):
        if not self._ready or not self.pages or self._anchoring:
            return
        n = len(self.pages)
        first, last = self._visible_range()
        gen = self._gen
        stale = lambda g=gen: g != self._gen

        for i in range(max(0, first - 2), min(n - 1, last + 4) + 1):
            pg = self.pages[i]
            if pg.state == "idle":
                pg.state = "loading"
                prio = 100 if first <= i <= last else 50
                self.loader.request(("manga", gen, i), self._paths[i], self.DECODE_WIDTH, prio, stale)

        keep_lo, keep_hi = first - 8, last + 10     # xa hơn thì giải phóng RAM
        for pg in self.pages:
            if pg.state in ("loaded", "error") and not (keep_lo <= pg.index <= keep_hi):
                pg.clear_image()

    def _on_loaded(self, key, img):
        if key[0] != "manga" or key[1] != self._gen:
            return
        pg = self.pages[key[2]]
        if pg.set_image(img):
            self._keep_anchor(lambda: pg.set_width(self._width))
        self._schedule_refresh()


# ── Cửa sổ chính ────────────────────────────────────────────────────────────
class ViewerWindow(QMainWindow):
    def __init__(self, initial_path=None):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(760, 480)
        self.resize(1180, 780)
        self.setAcceptDrops(True)

        icon_file = resource_path("icon.ico")
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))

        self.settings = QSettings("iViewer", "iViewer")
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)

        self.image_paths = []
        self.folder = None
        self.current_index = 0
        self.mode = "single"
        self._manga_folder = None
        self._titlebar_done = False
        self._pending = set()
        self.cache = PixmapCache(8)
        self._icon_btns = []
        self.theme_key = DEFAULT_THEME

        self.single_loader = ImageLoader(2)
        self.single_loader.loaded.connect(self._on_single_loaded)

        self._build_ui()
        self.apply_theme(self.settings.value("theme", DEFAULT_THEME), save=False)
        self._build_shortcuts()
        self._update_controls()

        if initial_path:
            self.load_from_path(initial_path)

    # ── UI ──
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # Toolbar
        self.toolbar = QFrame()
        self.toolbar.setObjectName("toolbar")
        self.toolbar.setFixedHeight(52)
        h = QHBoxLayout(self.toolbar)
        h.setContentsMargins(14, 0, 14, 0)
        h.setSpacing(6)

        self.btn_open = QPushButton("  Mở ảnh")
        self.btn_open.setObjectName("outline")
        self.btn_open.setIcon(make_icon("folder"))
        self.btn_open.setIconSize(QSize(16, 16))
        self._icon_btns.append((self.btn_open, "folder"))
        self.btn_open.setToolTip("Mở ảnh  (Ctrl+O)\nMở thư mục  (Ctrl+Shift+O)")
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.clicked.connect(self.open_file_dialog)
        h.addWidget(self.btn_open)
        h.addSpacing(10)

        self.lbl_name = ElidedLabel()
        self.lbl_name.setObjectName("title")
        h.addWidget(self.lbl_name, 1)

        self.lbl_zoom = QLabel("")
        self.lbl_zoom.setObjectName("muted")
        self.lbl_zoom.setMinimumWidth(44)
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(self.lbl_zoom)

        self.btn_prev = self._icon_button("left", "Ảnh trước  (←)", self.prev_image)
        h.addWidget(self.btn_prev)

        self.lbl_counter = QLabel("")
        self.lbl_counter.setObjectName("counter")
        self.lbl_counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_counter.setMinimumWidth(78)
        h.addWidget(self.lbl_counter)

        self.btn_next = self._icon_button("right", "Ảnh sau  (→)", self.next_image)
        h.addWidget(self.btn_next)
        h.addSpacing(8)

        # Segmented control
        seg = QFrame()
        seg.setObjectName("segment")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.btn_single = QPushButton("Xem đơn")
        self.btn_manga = QPushButton("Đọc manga")
        group = QButtonGroup(self)
        group.setExclusive(True)
        for b, m in ((self.btn_single, "single"), (self.btn_manga, "manga")):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            group.addButton(b)
            b.clicked.connect(lambda _=False, mode=m: self.set_mode(mode))
            sl.addWidget(b)
        self.btn_single.setChecked(True)
        self.btn_single.setToolTip("Xem từng ảnh  (M)")
        self.btn_manga.setToolTip("Cuộn dọc liên tục  (M)")
        h.addWidget(seg)
        h.addSpacing(4)

        self.btn_settings = self._icon_button("settings", "Giao diện", self.show_theme_popover)
        h.addWidget(self.btn_settings)
        self.btn_full = self._icon_button("expand", "Toàn màn hình  (F11)", self.toggle_fullscreen)
        h.addWidget(self.btn_full)
        v.addWidget(self.toolbar)

        # Content
        self.stack = QStackedWidget()
        self.empty = EmptyState()
        self.empty.open_clicked.connect(self.open_file_dialog)
        self.single_view = PhotoView()
        self.single_view.zoom_changed.connect(
            lambda s: self.lbl_zoom.setText(f"{round(s * 100)}%"))
        self.manga_view = MangaView()
        self.manga_view.page_changed.connect(self._on_manga_page)
        for w in (self.empty, self.single_view, self.manga_view):
            self.stack.addWidget(w)
        v.addWidget(self.stack, 1)

        self.toast = Toast(root)

    def _icon_button(self, icon, tip, slot):
        b = QPushButton()
        b.setObjectName("icon")
        b.setIcon(make_icon(icon))
        b.setIconSize(QSize(18, 18))
        self._icon_btns.append((b, icon))
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def _build_shortcuts(self):
        def sc(seq, fn):
            QShortcut(QKeySequence(seq), self).activated.connect(fn)
        for k in ("Right", "D"):
            sc(k, self.next_image)
        for k in ("Left", "A"):
            sc(k, self.prev_image)
        sc("Space", lambda: self._space(+1))
        sc("Shift+Space", lambda: self._space(-1))
        sc("Home", lambda: self.go_to_edge(False))
        sc("End", lambda: self.go_to_edge(True))
        sc("M", lambda: self.set_mode("manga" if self.mode == "single" else "single"))
        sc("0", self.single_view.fit)
        sc("1", lambda: self._zoom(+1))
        sc("2", lambda: self._zoom(-1))
        sc("[", lambda: self.step_folder(-1))
        sc("]", lambda: self.step_folder(+1))
        sc("F11", self.toggle_fullscreen)
        sc("F", self.toggle_fullscreen)
        sc("Esc", self.exit_fullscreen)
        sc("Ctrl+O", self.open_file_dialog)
        sc("Ctrl+Shift+O", self.open_folder_dialog)

    # ── Windows: title bar tối, đồng màu với nền ──
    def showEvent(self, e):
        super().showEvent(e)
        if not self._titlebar_done:
            self._titlebar_done = True
            self._style_windows_titlebar()

    def _style_windows_titlebar(self):
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            flag = ctypes.c_int(1 if T["dark"] else 0)
            for attr in (20, 19):  # IMMERSIVE_DARK_MODE (Win11/Win10 mới / Win10 cũ)
                if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(flag), 4) == 0:
                    break
            for attr, col in ((35, T["bg"]), (34, T["border"]), (36, T["fg"])):  # caption / border / text (Win11)
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(_hex_bgr(col))), 4)
        except Exception:
            pass

    # ── Theme ──
    def apply_theme(self, key, save=True):
        if key not in THEMES:
            key = DEFAULT_THEME
        self.theme_key = key
        T.clear()
        T.update(THEMES[key])
        app = QApplication.instance()
        app.setPalette(make_palette())
        app.setStyleSheet(build_qss())
        for btn, name in self._icon_btns:
            btn.setIcon(make_icon(name))
        self.empty.refresh_theme()
        self.single_view.apply_theme()
        for pg in self.manga_view.pages:
            pg.update()
        self._style_windows_titlebar()
        if save:
            self.settings.setValue("theme", key)

    def show_theme_popover(self):
        pop = ThemePopover(self, self.theme_key)
        pop.chosen.connect(self.apply_theme)
        pop.adjustSize()
        pos = self.btn_settings.mapToGlobal(
            QPoint(self.btn_settings.width() - pop.width(), self.btn_settings.height() + 8))
        pop.move(pos)
        pop.show()

    # ── Mở file / thư mục ──
    def _last_dir(self):
        d = self.settings.value("last_dir", "")
        return d if d and os.path.isdir(d) else str(Path.home())

    def open_file_dialog(self):
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTS))
        path, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh", self._last_dir(), f"Ảnh ({exts})")
        if path:
            self.load_from_path(path)

    def open_folder_dialog(self):
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục ảnh", self._last_dir())
        if path:
            self.load_from_path(path)

    def load_from_path(self, file_path):
        try:
            target = Path(file_path).resolve()
        except OSError:
            return
        if target.is_dir():
            folder, start = target, None
        elif target.is_file():
            folder, start = target.parent, target
        else:
            return

        paths = collect_images(folder)
        if not paths:
            self.toast.show_message("Không tìm thấy ảnh trong thư mục này")
            return

        self.folder = folder
        self.image_paths = paths
        self.current_index = paths.index(start) if start in paths else 0
        self.settings.setValue("last_dir", str(folder))

        self.cache.clear()
        self._pending.clear()
        self._manga_folder = None
        self._show_mode()

    # ── Chế độ ──
    def set_mode(self, mode):
        if mode == self.mode:
            self._sync_segment()
            return
        if self.mode == "manga" and self.image_paths:
            self.current_index = self.manga_view.current_page()
        self.mode = mode
        self._show_mode()

    def _sync_segment(self):
        self.btn_single.setChecked(self.mode == "single")
        self.btn_manga.setChecked(self.mode == "manga")

    def _show_mode(self):
        self._sync_segment()
        if not self.image_paths:
            self.stack.setCurrentWidget(self.empty)
        elif self.mode == "single":
            self.stack.setCurrentWidget(self.single_view)
            self.show_current()
        else:
            self.stack.setCurrentWidget(self.manga_view)
            if self._manga_folder != self.folder:
                self._manga_folder = self.folder
                self.manga_view.set_paths(self.image_paths, self.current_index)
            else:
                self.manga_view.scroll_to_page(self.current_index)
            self.manga_view.setFocus()
        self._update_controls()
        self._refresh_info()

    def _update_controls(self):
        has = bool(self.image_paths)
        single = self.mode == "single"
        self.btn_prev.setVisible(single and has)
        self.btn_next.setVisible(single and has)
        self.lbl_zoom.setVisible(single and has)

    def _refresh_info(self):
        n = len(self.image_paths)
        if not n:
            self.lbl_name.set_full_text("")
            self.lbl_counter.setText("")
            self.setWindowTitle(APP_NAME)
            return
        if self.mode == "single":
            name = self.image_paths[self.current_index].name
            self.lbl_counter.setText(f"{self.current_index + 1} / {n}")
        else:
            name = self.folder.name
            self.lbl_counter.setText(f"Trang {self.manga_view.current_page() + 1} / {n}")
        self.lbl_name.set_full_text(name)
        self.setWindowTitle(f"{name} — {APP_NAME}")

    # ── Xem đơn ──
    def show_current(self):
        path = self.image_paths[self.current_index]
        pm = self.cache.get(str(path))
        if pm is not None:
            self.single_view.set_pixmap(pm)
        else:
            self._request_single(path, 100)
        self._refresh_info()
        self._prefetch()

    def _request_single(self, path, priority):
        key = str(path)
        if key in self._pending:
            return
        self._pending.add(key)
        self.single_loader.request(("single", key), path, 0, priority)

    def _prefetch(self):
        n = len(self.image_paths)
        for off in (1, -1, 2):
            p = self.image_paths[(self.current_index + off) % n]
            if self.cache.get(str(p)) is None:
                self._request_single(p, 10)

    def _on_single_loaded(self, key, img):
        path_s = key[1]
        self._pending.discard(path_s)
        is_current = bool(self.image_paths) and path_s == str(self.image_paths[self.current_index])
        if img.isNull():
            if is_current:
                self.toast.show_message("Không thể mở ảnh này")
            return
        pm = QPixmap.fromImage(img)
        self.cache.put(path_s, pm)
        if is_current and self.mode == "single":
            self.single_view.set_pixmap(pm)

    def next_image(self):
        self._step(+1)

    def prev_image(self):
        self._step(-1)

    def _step(self, d):
        if not self.image_paths or self.mode != "single":
            return
        n = len(self.image_paths)
        new = (self.current_index + d) % n
        if (d > 0 and new == 0) or (d < 0 and new == n - 1):
            self.toast.show_message("Đã quay vòng " + ("về ảnh đầu tiên" if d > 0 else "tới ảnh cuối cùng"))
        self.current_index = new
        self.show_current()

    def _zoom(self, d):
        if self.mode == "single":
            self.single_view.zoom_step(1.25 if d > 0 else 0.8)
        elif self.image_paths:
            self.manga_view.adjust_width(80 * d)

    def _space(self, d):
        if self.mode == "manga":
            self.manga_view.scroll_page(d)
        else:
            self._step(d)

    def go_to_edge(self, last):
        if not self.image_paths:
            return
        idx = len(self.image_paths) - 1 if last else 0
        if self.mode == "single":
            self.current_index = idx
            self.show_current()
        else:
            self.manga_view.scroll_to_page(idx, animate=True)

    def _on_manga_page(self, idx):
        self.current_index = idx
        self._refresh_info()

    def step_folder(self, step):
        """Nhảy sang thư mục (chapter) kế trước/sau có chứa ảnh."""
        if not self.folder:
            return
        try:
            dirs = natsorted([d for d in self.folder.parent.iterdir() if d.is_dir()],
                             key=lambda d: d.name, alg=ns.IGNORECASE)
            i = dirs.index(self.folder) + step
        except (OSError, ValueError):
            return
        while 0 <= i < len(dirs):
            if collect_images(dirs[i]):
                self.load_from_path(dirs[i])
                self.toast.show_message(dirs[i].name)
                return
            i += step
        self.toast.show_message("Không còn thư mục nào nữa")

    # ── Toàn màn hình ──
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
            self.toast.show_message("Nhấn Esc để thoát toàn màn hình")

    def exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange and hasattr(self, "toolbar"):
            fs = self.isFullScreen()
            self.toolbar.setVisible(not fs)
        super().changeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.reposition()

    # ── Kéo thả ──
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.load_from_path(urls[0].toLocalFile())

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        self.single_loader.shutdown()
        self.manga_view.shutdown()
        super().closeEvent(e)


def main():
    if hasattr(QImageReader, "setAllocationLimit"):
        QImageReader.setAllocationLimit(0)      # cho phép ảnh/trang manga rất lớn
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(make_palette())
    app.setStyleSheet(build_qss())
    initial = sys.argv[1] if len(sys.argv) > 1 else None   # "Open with" của Windows
    win = ViewerWindow(initial)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()