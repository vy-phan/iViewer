# Hướng Dẫn Tạo Tool Xem Ảnh & Đọc Manga Hiện Đại (Python + uv)

Tool xem ảnh nhẹ, giao diện Dark Mode tối giản hiện đại (lấy cảm hứng từ Windows 11), quản lý dự án bằng **`uv`**, tích hợp sẵn **Open with** của Windows và có 2 chế độ:
1. **Single Mode:** Xem từng ảnh, zoom/kéo thả mượt mà, chuyển ảnh Trái/Phải lặp vô tận không giới hạn.
2. **Manga Mode:** Cuộn dọc toàn bộ ảnh trong thư mục như đang đọc trên web truyện, load ngầm đa luồng không gây đơ máy.

---

## 1. Cấu trúc thư mục dự án

Khi khởi tạo với `uv`, thư mục `MangaPhotoViewer` sẽ có cấu trúc gọn gàng như sau:

```text
MangaPhotoViewer/
│
├── .venv/              # Môi trường ảo do uv tự tạo & quản lý
├── pyproject.toml      # File quản lý thư viện & cấu hình dự án (thay cho requirements.txt)
├── uv.lock             # File khóa phiên bản thư viện do uv tự tạo
├── icon.ico            # Icon của ứng dụng (bạn tự chuẩn bị)
├── main.py             # File code chính của tool
└── build.bat           # File chạy nhanh lệnh đóng gói thành .exe (tùy chọn)
```

> **Mẹo lấy `icon.ico`:** Bạn có thể lên trang *Flaticon* hoặc *Icons8* tải một icon `.png` đẹp mắt, sau đó chuyển đổi sang `.ico` (tìm "png to ico" trên Google) và bỏ vào thư mục dự án.

---

## 2. Khởi tạo dự án & Cài thư viện bằng `uv`

Nếu máy bạn chưa cài `uv`, mở PowerShell và chạy lệnh sau để cài đặt:
```powershell
winget install --id=astral-sh.uv -e
```

Tiếp theo, mở Terminal tại nơi muốn lưu code và chạy lần lượt các lệnh sau:

```bash
# 1. Tạo thư mục và khởi tạo dự án uv
mkdir MangaPhotoViewer
cd MangaPhotoViewer
uv init

# 2. Cài đặt thư viện chạy app
uv add PySide6 natsort

# 3. Cài đặt PyInstaller vào nhóm dev để đóng gói .exe
uv add --dev pyinstaller
```

---

## 3. Code hoàn chỉnh (`main.py`)

Mở file `main.py` mà `uv init` vừa tạo ra, xóa hết code mẫu bên trong và dán toàn bộ đoạn code sau vào:

```python
import sys
import os
import ctypes
from pathlib import Path
from natsort import natsorted

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QStackedWidget, QScrollArea, QGraphicsView,
    QGraphicsScene, QGraphicsPixmapItem, QFileDialog, QFrame, QSizePolicy
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap, QImage, QPainter, QIcon, QKeySequence, QShortcut

# Các định dạng ảnh hỗ trợ
SUPPORTED_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif'}


def resource_path(relative_path):
    """Lấy đường dẫn file tài nguyên (hỗ trợ cả lúc chạy dev và khi đã đóng gói .exe)"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


class MangaLoaderThread(QThread):
    """Luồng chạy ngầm để load và resize ảnh cho chế độ Manga mà không làm đơ giao diện"""
    image_loaded = Signal(int, QImage)

    def __init__(self, image_paths, target_width=900):
        super().__init__()
        self.image_paths = image_paths
        self.target_width = target_width
        self._is_running = True

    def run(self):
        for idx, path in enumerate(self.image_paths):
            if not self._is_running:
                break
            img = QImage(str(path))
            if not img.isNull():
                # Resize ảnh nếu quá to để cuộn mượt và tiết kiệm RAM
                if img.width() > self.target_width:
                    img = img.scaledToWidth(self.target_width, Qt.SmoothTransformation)
                self.image_loaded.emit(idx, img)

    def stop(self):
        self._is_running = False


class SinglePhotoView(QGraphicsView):
    """Khung xem từng ảnh hỗ trợ Zoom chuột và Kéo thả"""
    def __init__(self):
        super().__init__()
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.pixmap_item = QGraphicsPixmapItem()
        self.scene.addItem(self.pixmap_item)

        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet("background-color: #121214;")

        self._is_zoomed = False

    def set_image(self, path):
        pixmap = QPixmap(str(path))
        self.pixmap_item.setPixmap(pixmap)
        self.scene.setSceneRect(self.pixmap_item.boundingRect())
        self._is_zoomed = False
        self.fit_image()

    def fit_image(self):
        if not self.pixmap_item.pixmap().isNull():
            self.fitInView(self.pixmap_item, Qt.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._is_zoomed:
            self.fit_image()

    def wheelEvent(self, event):
        if self.pixmap_item.pixmap().isNull():
            return
        zoom_in_factor = 1.15
        zoom_out_factor = 1 / zoom_in_factor
        self._is_zoomed = True

        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        if event.angleDelta().y() > 0:
            self.scale(zoom_in_factor, zoom_in_factor)
        else:
            self.scale(zoom_out_factor, zoom_out_factor)

    def mouseDoubleClickEvent(self, event):
        """Click đúp để reset về kích thước vừa màn hình"""
        self._is_zoomed = False
        self.fit_image()
        super().mouseDoubleClickEvent(event)


class MangaScrollView(QScrollArea):
    """Khung đọc Manga cuộn dọc"""
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet("""
            QScrollArea { background-color: #121214; }
            QScrollBar:vertical {
                border: none;
                background: #18181b;
                width: 10px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #3f3f46;
                min-height: 30px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover { background: #52525b; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

        self.container = QWidget()
        self.container.setStyleSheet("background-color: #121214;")
        self.layout = QVBoxLayout(self.container)
        self.layout.setAlignment(Qt.AlignHCenter)
        self.layout.setSpacing(6)
        self.layout.setContentsMargins(0, 15, 0, 30)
        self.setWidget(self.container)

        self.labels = []

    def prepare_placeholders(self, count):
        """Xóa ảnh cũ và tạo khung chờ"""
        while self.layout.count():
            item = self.layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.labels.clear()

        for i in range(count):
            lbl = QLabel(f"Đang tải trang {i + 1}...")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setMinimumHeight(400)
            lbl.setStyleSheet("color: #71717a; font-size: 13px;")
            self.layout.addWidget(lbl)
            self.labels.append(lbl)

    def update_image(self, idx, qimage):
        if 0 <= idx < len(self.labels):
            pixmap = QPixmap.fromImage(qimage)
            lbl = self.labels[idx]
            lbl.setMinimumHeight(0)
            lbl.setPixmap(pixmap)


class ModernPhotoViewer(QMainWindow):
    def __init__(self, initial_path=None):
        super().__init__()
        self.setWindowTitle("Modern Photo & Manga Viewer")
        self.resize(1100, 750)
        self.setAcceptDrops(True)  # Hỗ trợ kéo thả ảnh vào cửa sổ

        # Set Icon
        icon_file = resource_path("icon.ico")
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))

        # Bật Dark Titlebar cho Windows 10/11
        self._enable_dark_titlebar()

        self.image_paths = []
        self.current_index = 0
        self.loader_thread = None
        self.manga_loaded_folder = None

        self._setup_ui()
        self._setup_shortcuts()

        if initial_path:
            self.load_from_path(initial_path)

    def _enable_dark_titlebar(self):
        try:
            hwnd = int(self.winId())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4
            )
        except Exception:
            pass

    def _setup_ui(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #121214; }
            QWidget { font-family: 'Segoe UI', sans-serif; color: #f4f4f5; }
            QPushButton {
                background-color: #27272a;
                border: 1px solid #3f3f46;
                border-radius: 6px;
                padding: 6px 14px;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton:hover { background-color: #3f3f46; }
            QPushButton:pressed { background-color: #18181b; }
            QPushButton:checked {
                background-color: #3b82f6;
                border-color: #2563eb;
                color: white;
            }
        """)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- THANH TOOLBAR HIỆN ĐẠI ---
        toolbar = QFrame()
        toolbar.setFixedHeight(52)
        toolbar.setStyleSheet("background-color: #18181b; border-bottom: 1px solid #27272a;")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(16, 0, 16, 0)
        tb_layout.setSpacing(10)

        btn_open = QPushButton("📂 Mở Ảnh")
        btn_open.clicked.connect(self.open_file_dialog)
        tb_layout.addWidget(btn_open)

        self.lbl_info = QLabel("Kéo thả ảnh vào đây hoặc ấn Mở Ảnh")
        self.lbl_info.setStyleSheet("color: #a1a1aa; font-size: 13px; margin-left: 8px;")
        self.lbl_info.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb_layout.addWidget(self.lbl_info)

        # Cụm nút điều hướng Trái / Phải
        self.btn_prev = QPushButton("◀")
        self.btn_prev.setFixedWidth(40)
        self.btn_prev.clicked.connect(self.prev_image)
        tb_layout.addWidget(self.btn_prev)

        self.btn_next = QPushButton("▶")
        self.btn_next.setFixedWidth(40)
        self.btn_next.clicked.connect(self.next_image)
        tb_layout.addWidget(self.btn_next)

        # Cụm chuyển đổi chế độ Single | Manga
        self.btn_single_mode = QPushButton("🖼️ Xem Đơn")
        self.btn_single_mode.setCheckable(True)
        self.btn_single_mode.setChecked(True)
        self.btn_single_mode.clicked.connect(lambda: self.switch_mode(0))

        self.btn_manga_mode = QPushButton("📖 Đọc Manga")
        self.btn_manga_mode.setCheckable(True)
        self.btn_manga_mode.clicked.connect(lambda: self.switch_mode(1))

        tb_layout.addWidget(self.btn_single_mode)
        tb_layout.addWidget(self.btn_manga_mode)

        btn_fullscreen = QPushButton("⛶")
        btn_fullscreen.setToolTip("Toàn màn hình (F11)")
        btn_fullscreen.setFixedWidth(40)
        btn_fullscreen.clicked.connect(self.toggle_fullscreen)
        tb_layout.addWidget(btn_fullscreen)

        main_layout.addWidget(toolbar)

        # --- KHU VỰC HIỂN THỊ ---
        self.stack = QStackedWidget()
        self.single_view = SinglePhotoView()
        self.manga_view = MangaScrollView()

        self.stack.addWidget(self.single_view)
        self.stack.addWidget(self.manga_view)
        main_layout.addWidget(self.stack)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence(Qt.Key_Right), self, self.next_image)
        QShortcut(QKeySequence(Qt.Key_D), self, self.next_image)
        QShortcut(QKeySequence(Qt.Key_Left), self, self.prev_image)
        QShortcut(QKeySequence(Qt.Key_A), self, self.prev_image)
        QShortcut(QKeySequence(Qt.Key_M), self, self.toggle_mode)
        QShortcut(QKeySequence(Qt.Key_F11), self, self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key_Escape), self, self.exit_fullscreen)
        QShortcut(QKeySequence("Ctrl+O"), self, self.open_file_dialog)

    def open_file_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Chọn ảnh", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
        )
        if file_path:
            self.load_from_path(file_path)

    def load_from_path(self, file_path):
        target = Path(file_path).resolve()
        if not target.exists():
            return

        folder = target.parent if target.is_file() else target
        # Quét toàn bộ ảnh trong thư mục và sắp xếp chuẩn Natural Sort (1, 2, ..., 10)
        raw_files = [
            f for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS
        ]
        self.image_paths = natsorted(raw_files, key=lambda x: x.name)

        if not self.image_paths:
            return

        # Tìm vị trí ảnh vừa mở
        if target.is_file() and target in self.image_paths:
            self.current_index = self.image_paths.index(target)
        else:
            self.current_index = 0

        self.manga_loaded_folder = None  # Reset cache Manga khi đổi thư mục
        self.update_single_view()

        # Nếu đang ở chế độ Manga thì load lại list mới
        if self.stack.currentIndex() == 1:
            self.load_manga_view()

    def update_single_view(self):
        if not self.image_paths:
            return
        current_file = self.image_paths[self.current_index]
        self.single_view.set_image(current_file)
        self.lbl_info.setText(f"{current_file.name}   •   {self.current_index + 1} / {len(self.image_paths)}")
        self.setWindowTitle(f"{current_file.name} - Modern Viewer")

    def next_image(self):
        if not self.image_paths or self.stack.currentIndex() != 0:
            return
        # Vòng lặp vô tận: đến cuối tự quay về đầu
        self.current_index = (self.current_index + 1) % len(self.image_paths)
        self.update_single_view()

    def prev_image(self):
        if not self.image_paths or self.stack.currentIndex() != 0:
            return
        # Vòng lặp vô tận: đang ở đầu tự nhảy về cuối
        self.current_index = (self.current_index - 1) % len(self.image_paths)
        self.update_single_view()

    def switch_mode(self, mode_index):
        self.stack.setCurrentIndex(mode_index)
        self.btn_single_mode.setChecked(mode_index == 0)
        self.btn_manga_mode.setChecked(mode_index == 1)
        self.btn_prev.setVisible(mode_index == 0)
        self.btn_next.setVisible(mode_index == 0)

        if mode_index == 1 and self.image_paths:
            current_folder = self.image_paths[0].parent
            if self.manga_loaded_folder != current_folder:
                self.load_manga_view()

    def toggle_mode(self):
        next_mode = 1 if self.stack.currentIndex() == 0 else 0
        self.switch_mode(next_mode)

    def load_manga_view(self):
        if self.loader_thread and self.loader_thread.isRunning():
            self.loader_thread.stop()
            self.loader_thread.wait()

        self.manga_loaded_folder = self.image_paths[0].parent
        self.manga_view.prepare_placeholders(len(self.image_paths))
        self.manga_view.verticalScrollBar().setValue(0)

        self.loader_thread = MangaLoaderThread(self.image_paths, target_width=950)
        self.loader_thread.image_loaded.connect(self.manga_view.update_image)
        self.loader_thread.start()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            self.load_from_path(urls[0].toLocalFile())

    def closeEvent(self, event):
        if self.loader_thread and self.loader_thread.isRunning():
            self.loader_thread.stop()
            self.loader_thread.wait()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    # Lấy đường dẫn file ảnh nếu được mở thông qua "Open with" của Windows
    initial_file = sys.argv[1] if len(sys.argv) > 1 else None
    window = ModernPhotoViewer(initial_file)
    window.show()
    sys.exit(app.exec())
```

---

## 4. Chạy thử & Đóng gói thành `.exe`

### Chạy thử bằng `uv`
```bash
uv run main.py
```

### Đóng gói thành file `.exe` (Kèm Icon)
Chạy lệnh sau bằng `uv run` để PyInstaller tự động dùng đúng thư viện trong `.venv`:

```bash
uv run pyinstaller --noconsole --onefile --icon=icon.ico --add-data "icon.ico;." --name MangaViewer main.py
```
*(Nếu bạn chưa có file `icon.ico`, hãy xóa đoạn `--icon=icon.ico --add-data "icon.ico;."` đi).*

> **Tạo file `build.bat` (Khuyên dùng):** Bạn có thể tạo file `build.bat` với nội dung là dòng lệnh `uv run pyinstaller ...` ở trên. Sau này mỗi lần chỉnh sửa code, chỉ cần click đúp vào `build.bat` là tự động build ra file mới.

Sau khi chạy xong, vào thư mục `dist/` bạn sẽ thấy file **`MangaViewer.exe`**. Hãy copy file này ra một nơi cố định (ví dụ `C:\Tools\MangaViewer.exe`).

---

## 5. Gắn vào "Open with" trên Windows

Để mỗi lần click đúp vào ảnh trên máy là tool tự động bật lên:

1. Chọn một file ảnh bất kỳ (`.jpg`, `.png`, `.webp`...) trên Windows.
2. **Chuột phải** -> Chọn **Open with** -> **Choose another app**.
3. Kéo xuống dưới cùng chọn **Choose an app on your PC** (hoặc *More apps* -> *Look for another app on this PC*).
4. Trỏ đường dẫn tới file `MangaViewer.exe` của bạn.
5. Chọn nút **Always** (hoặc tích vào ô *Always use this app to open...*).

---

## 6. Phím tắt điều khiển nhanh

* `Mũi tên Trái / Phải` hoặc `A / D`: Chuyển ảnh trước / sau (lặp vô tận).
* `Lăn chuột`: Zoom to / nhỏ (trong chế độ Xem Đơn).
* `Click đúp chuột`: Đưa ảnh về kích thước chuẩn vừa màn hình.
* `M`: Chuyển nhanh qua lại giữa **Xem Đơn** và **Đọc Manga**.
* `F11`: Bật / Tắt toàn màn hình (`Esc` để thoát).
* `Ctrl + O`: Mở ảnh khác.
* **Kéo thả:** Kéo trực tiếp file ảnh hoặc cả thư mục ảnh từ Windows thả vào cửa sổ tool để xem ngay.