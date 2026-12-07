#mbq_functions.py
#© Beakfx, 2026
#combines ImageFolder, ImageCanvas, WorkflowCache classes to single file.

from PySide6.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QLabel,
)
from PySide6.QtGui import QPixmap, QDragEnterEvent, QDropEvent, QPainter, QImageReader, QFont, QColor, QPen
from PySide6.QtCore import Qt, Signal, QTimer, QRectF, QPointF
from PySide6.QtOpenGLWidgets import QOpenGLWidget
import os
from pathlib import Path
from datetime import datetime



class ImageFolder:
    SUPPORTED_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif"}

    def __init__(self, folder_path, start_file=None):
        """
        folder_path: Path to scan for images
        start_file: optional file path to set as the initial index
        """
        self.folder_path = Path(folder_path)
        self.files = []
        self.subdirs = []
        self.index = 0

        self.scan_folder()

        # If a specific start file was given, set index to that
        if start_file:
            try:
                self.index = [f["path"] for f in self.files].index(str(Path(start_file)))
            except ValueError:
                pass  # if not found, just leave at 0

    def scan_folder(self):
        """Populate self.files with image metadata"""
        if not self.folder_path.exists():
            self.files = []
            self.subdirs = []
            return

        all_files = [
            f for f in self.folder_path.iterdir()
            if f.suffix.lower() in self.SUPPORTED_EXTS and f.is_file()
        ]

        self.files = []
        for f in sorted(all_files, key=lambda x: x.name.lower()):
            # Get basic info
            file_info = {
                "path": str(f),
                "name": f.name,
                "size": f.stat().st_size,
                "modified": datetime.fromtimestamp(f.stat().st_mtime),
            }

            # Sniff image dimensions without loading fully
            try:
                reader = QImageReader(str(f))
                if reader.canRead():
                    size = reader.size()
                    file_info["width"] = size.width()
                    file_info["height"] = size.height()
                else:
                    file_info["width"] = None
                    file_info["height"] = None
            except Exception as e:
                print(f"⚠️ Could not read image size for {f.name}: {e}")
                file_info["width"] = None
                file_info["height"] = None

            self.files.append(file_info)

        self.subdirs = sorted(
            [d for d in self.folder_path.iterdir()
             if d.is_dir() and not d.name.startswith('.')],
            key=lambda d: d.name.lower()
        )
        self.index = 0

    def current(self):
        if self.files:
            return self.files[self.index]
        return None

    def next(self):
        if not self.files:
            return None
        self.index = (self.index + 1) % len(self.files)
        return self.current()

    def prev(self):
        if not self.files:
            return None
        self.index = (self.index - 1) % len(self.files)
        return self.current()

    def remove(self, path: str):
        try:
            idx = [f["path"] for f in self.files].index(path)
        except ValueError:
            return
        self.files.pop(idx)
        if self.files:
            self.index = min(idx, len(self.files) - 1)
        else:
            self.index = 0






"""this defines the 'canvas' class, meaning the area where images are dropped and displayed"""

# Compare wipe. WIPE_BLUE is the UI accent (bulb, filmstrip outline, label);
# the bar itself is a darker 1 px line with a Flame-style handle on it.
WIPE_BLUE      = "#3d8eff"
WIPE_BAR       = "#2a2ac8"
_WIPE_HANDLE_GREEN = "#3ad13a"
_WIPE_HANDLE_RED   = "#e02424"
_WIPE_GRAB_PX  = 9


class ImageCanvas(QGraphicsView):
    fileDropped = Signal(str)
    wipeMoved   = Signal(float)     # bar position, 0..1 across the image

    def __init__(self, parent=None):
        super().__init__(parent)

        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setBackgroundBrush(Qt.black)
        self.setAcceptDrops(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.image_item: QGraphicsPixmapItem | None = None
        self._original_pixmap: QPixmap | None = None   # full-res source, never overwritten
        self._native_size = None                        # original_pixmap.size(), cached
        self._lod_active: bool = False                  # True if image_item holds a resample
        self._lod_timer = QTimer(self)
        self._lod_timer.setSingleShot(True)
        self._lod_timer.timeout.connect(self._apply_lod)
        self._LOD_THRESHOLD = 0.5     # below this effective scale, swap to a resample
        self._LOD_DEBOUNCE_MS = 75    # tune after visual testing
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setRenderHint(QPainter.SmoothPixmapTransform, True)
        self.setViewport(QOpenGLWidget())
        self.setFocusPolicy(Qt.StrongFocus)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)

        self.zoom_locked = False
        self.fit_locked  = False
        self._pan_start = None
        self._middle_press_pos = None
        self._zoom_anchor_vp = None
        self._zoom_anchor_scene = None
        self._overlay_label: QLabel | None = None
        self._wedge_corner: str = "bottom_left"
        self._text_scale: float = 1.0   # set by the viewer's Text Size control

        # Compare: a pinned "Before" drawn over the current image. Stored as a
        # pixmap, not a folder index, so it survives folder changes.
        self._before_pixmap: QPixmap | None = None
        self._before_lod: QPixmap | None = None   # resample for low zoom, like the main image
        self._wipe_on: bool = False
        self._wipe_frac: float = 0.5      # bar position across the current image
        self._handle_frac_y: float = 0.5  # handle height on the bar, 0..1 of the viewport
        self._peek: bool = False          # right mouse held: show the whole Before
        self._wipe_drag: bool = False
        self._before_label: QLabel | None = None
        self._before_name: str = ""
        # Foreground (bar, Before) is drawn in viewport space; scroll-blit
        # optimisation would smear it, so always repaint the whole viewport.
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

        self._hint_label = QLabel("Drop an image here  ·  Ctrl+O", self.viewport())
        self._hint_label.setAlignment(Qt.AlignCenter)
        self._style_hint_label()
        self._hint_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._hint_label.setGeometry(0, 0,
            self.viewport().width(), self.viewport().height())
        self._hint_label.show()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Right, Qt.Key_Left):
            main_window = self.window()
            if main_window:
                main_window.keyPressEvent(event)
            event.accept()
        else:
            super().keyPressEvent(event)

    def _zoom_at(self, factor: float):
        current = self.transform().m11()
        target = current * factor
        if not (0.02 < target < 100.0):
            return
        # Snap to exactly 100% when a wheel step would cross over it, so you
        # can reliably land on pixel-perfect zoom without needing the R key.
        if (current - 1.0) * (target - 1.0) < 0:
            factor = 1.0 / current
        self.scale(factor, factor)
        # Keep the press-point anchor fixed in the viewport
        new_vp = self.mapFromScene(self._zoom_anchor_scene)
        delta = new_vp - self._zoom_anchor_vp
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + delta.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + delta.y())
        self._schedule_lod_check()

    def _schedule_lod_check(self):
        self._lod_timer.start(self._LOD_DEBOUNCE_MS)

    def _apply_lod(self):
        """Swap to/from a resampled pixmap when zoomed past _LOD_THRESHOLD.

        Qt's bilinear minification (no mipmaps) aliases badly once the display
        scale drops far below 1:1 — worst on high-frequency content like UI
        screenshot text. Below threshold, substitute a software-resampled
        downscale (a real weighted resample) generated fresh from the original
        pixmap every time, never from a previously-downscaled one, so repeated
        zoom in/out never compounds quality loss. The swap uses the item's own
        setScale() rather than the view's transform, so transform().m11() stays
        a reliable "real" zoom level for everything else that reads it.
        """
        if self.image_item is None or self._original_pixmap is None:
            return

        scale = self.transform().m11()

        self._update_before_lod(scale)

        if scale >= self._LOD_THRESHOLD:
            if self._lod_active:
                self.image_item.setPixmap(self._original_pixmap)
                self.image_item.setScale(1.0)
                self._lod_active = False
            return

        native_w, native_h = self._native_size.width(), self._native_size.height()
        # Resample to the true PHYSICAL pixel count, not just native*scale (which
        # is logical/device-independent only). QOpenGLWidget renders to physical
        # pixels, so a logical-only target leaves the GPU to upscale our already-
        # downsampled pixmap by devicePixelRatio -- a second blur pass stacked on
        # top of the resample, right at the threshold crossing where it's most
        # visible. setDevicePixelRatio() on the result tells Qt this pixmap
        # already matches the physical grid, so no further GPU scaling happens.
        dpr = self.devicePixelRatioF()
        target_w = max(1, round(native_w * scale * dpr))
        target_h = max(1, round(native_h * scale * dpr))

        current = self.image_item.pixmap()
        if self._lod_active and current.width() == target_w and current.height() == target_h:
            return  # already resampled to this exact size

        resampled = self._original_pixmap.scaled(
            target_w, target_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation,
        )
        resampled.setDevicePixelRatio(dpr)
        self.image_item.setPixmap(resampled)
        device_independent_w = target_w / dpr
        self.image_item.setScale(native_w / device_independent_w)
        self._lod_active = True

    def wheelEvent(self, event):
        if event.angleDelta().y() == 0:
            event.ignore()
            return
        self._zoom_anchor_vp = event.position().toPoint()
        self._zoom_anchor_scene = self.mapToScene(self._zoom_anchor_vp)
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self._zoom_at(factor)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._near_wipe_bar(event.position().x()):
            self._wipe_drag = True
            # Handle jumps to where you grabbed the line, so it can be moved out of the way
            self._set_handle_y(event.position().y())
            self.viewport().update()
            event.accept()
        elif event.button() == Qt.RightButton and self._before_pixmap is not None:
            self._peek = True
            self._update_before_label()
            self.viewport().update()
            event.accept()
        elif event.button() == Qt.LeftButton:
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        elif event.button() == Qt.MiddleButton:
            self._middle_press_pos = event.position().toPoint()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._wipe_drag:
            r = self._image_vp_span()
            if r is not None and r[1] > r[0]:
                frac = (event.position().x() - r[0]) / (r[1] - r[0])
                self._wipe_frac = min(1.0, max(0.0, frac))
                self._set_handle_y(event.position().y())
                self.viewport().update()
                self.wipeMoved.emit(self._wipe_frac)
            event.accept()
        elif event.buttons() & Qt.LeftButton and self._pan_start is not None:
            delta = event.position().toPoint() - self._pan_start
            self._pan_start = event.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
        else:
            if not event.buttons():
                # unset, not Arrow: a viewport cursor would mask the pan hand set on the view
                if self._near_wipe_bar(event.position().x()):
                    self.viewport().setCursor(Qt.SplitHCursor)
                else:
                    self.viewport().unsetCursor()
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._wipe_drag:
            self._wipe_drag = False
            event.accept()
        elif event.button() == Qt.RightButton and self._peek:
            self._peek = False
            self._update_before_label()
            self.viewport().update()
            event.accept()
        elif event.button() == Qt.LeftButton:
            self._pan_start
            self.setCursor(Qt.ArrowCursor)
            event.accept()
        elif event.button() == Qt.MiddleButton:
            if self._middle_press_pos is not None:
                delta = event.position().toPoint() - self._middle_press_pos
                if delta.manhattanLength() <= 6:
                    self.reset_zoom()
            self._middle_press_pos = None
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    # --- Drag & Drop Events ---
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                file_path = url.toLocalFile()
                if os.path.isfile(file_path) and os.path.splitext(file_path)[1].lower() in (
                    ".png", ".jpg", ".jpeg", ".bmp", ".gif"
                ):
                    self.fileDropped.emit(file_path)
                    event.acceptProposedAction()
                    return
        event.ignore()

    # --- Image Handling ---
    def _show_pixmap(self, pixmap: QPixmap):
        self._original_pixmap = pixmap
        self._native_size = pixmap.size()
        self._lod_active = False
        self._lod_timer.stop()

        # Zoom lock pins where the image sits on screen, not the raw zoom % and
        # scroll values. Those are in scene pixels, so a 1k image after its 2k
        # upscale landed at the wrong spot. Record the old image's on-screen
        # left/top and width; the new image is matched to that framing.
        # Same-size images get the same zoom and offset as before.
        locked_frame = None
        if self.zoom_locked and self.image_item is not None:
            old = self.image_item.sceneBoundingRect()   # native size, LOD-safe
            if old.width() > 0:
                s = self.transform().m11()
                tl = self.mapFromScene(old.topLeft())
                locked_frame = (tl.x(), tl.y(), old.width() * s)

        if self._hint_label:
            self._hint_label.hide()
        self.scene.clear()
        self.image_item = QGraphicsPixmapItem(pixmap)
        self.image_item.setTransformationMode(Qt.SmoothTransformation)
        self.scene.addItem(self.image_item)
        rect = self.image_item.boundingRect()
        pad = max(rect.width(), rect.height()) * 2
        self.scene.setSceneRect(rect.adjusted(-pad, -pad, pad, pad))

        if locked_frame is not None:
            vp_left, vp_top, vp_width = locked_frame
            new_scale = vp_width / rect.width()
            self.resetTransform()
            self.scale(new_scale, new_scale)
            # Put the scene point that belongs at the viewport centre there
            c = self.viewport().rect().center()
            self.centerOn(rect.left() + (c.x() - vp_left) / new_scale,
                          rect.top() + (c.y() - vp_top) / new_scale)
            # centerOn() rounds, creeping ~1px per image; snap to the exact pixel
            tl = self.mapFromScene(rect.topLeft())
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + tl.x() - vp_left)
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + tl.y() - vp_top)
        elif self.zoom_locked:
            # Locked with nothing shown before: open at 100%, centred
            self.resetTransform()
            self.centerOn(rect.center())
        elif self.fit_locked:
            self.fit_zoom()
        else:
            self.resetTransform()   # 1:1 (100%)
            self.centerOn(rect.center())
        self.viewport().update()
        self._schedule_lod_check()

    def load_image(self, path: str):
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            self._show_pixmap(pixmap)

    def load_image_from_pixmap(self, pixmap: QPixmap):
        self._show_pixmap(pixmap)

    def original_pixmap(self) -> QPixmap | None:
        return self._original_pixmap

    def reset_zoom(self):
        if self.image_item:
            self.resetTransform()
            self.centerOn(self.image_item.sceneBoundingRect().center())
            self._schedule_lod_check()

    def fit_zoom(self):
        if not self.image_item:
            return
        # sceneBoundingRect(), not boundingRect() — the item may currently be
        # holding a downscaled LOD pixmap with a compensating setScale(), and
        # sceneBoundingRect() is the one that stays pinned to native image size
        # regardless of that (boundingRect() is item-local and would be wrong).
        r = self.image_item.sceneBoundingRect()
        vw, vh = self.viewport().width(), self.viewport().height()
        scale = min(vw / r.width(), vh / r.height())
        self.resetTransform()
        self.scale(scale, scale)
        self.centerOn(r.center())
        self._schedule_lod_check()

    def _spx(self, n: float) -> int:
        return max(1, round(n * self._text_scale))

    def _style_hint_label(self):
        self._hint_label.setStyleSheet(
            f"color: #555; font: {self._spx(16)}px 'Courier New'; background: transparent;"
        )

    def _style_overlay_label(self):
        self._overlay_label.setStyleSheet(
            "color: white; background-color: rgba(0,0,0,160);"
            f" padding: {self._spx(4)}px {self._spx(10)}px; border-radius: 3px;"
            f" font: bold {self._spx(14)}px 'Courier New';"
        )

    def set_text_scale(self, scale: float):
        """Scale the canvas overlay text (drop hint, wedge value) with the UI."""
        self._text_scale = scale
        self._style_hint_label()
        if self._overlay_label is not None:
            self._style_overlay_label()
            self._overlay_label.adjustSize()
            self._reposition_overlay()
        self._update_before_label()

    def set_wedge_overlay(self, text: str | None, corner: str = "bottom_left"):
        self._wedge_corner = corner
        if self._overlay_label is None:
            lbl = QLabel(self.viewport())
            self._overlay_label = lbl
            self._style_overlay_label()
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
            lbl.hide()
            self._overlay_label = lbl
        if not text:
            self._overlay_label.hide()
            self._reposition_before_label()
            return
        self._overlay_label.setText(text)
        self._overlay_label.adjustSize()
        self._overlay_label.show()
        self._reposition_overlay()
        self._overlay_label.raise_()
        self._reposition_before_label()

    def _reposition_overlay(self):
        lbl = self._overlay_label
        if lbl is None:
            return
        margin = 12
        w, h  = lbl.width(), lbl.height()
        vw    = self.viewport().width()
        vh    = self.viewport().height()
        positions = {
            "bottom_left":  (margin,          vh - h - margin),
            "bottom_right": (vw - w - margin, vh - h - margin),
            "top_left":     (margin,          margin),
            "top_right":    (vw - w - margin, margin),
        }
        x, y = positions.get(self._wedge_corner, positions["bottom_left"])
        lbl.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_locked:
            self.fit_zoom()
        self._reposition_overlay()
        self._reposition_before_label()
        if self._hint_label and self._hint_label.isVisible():
            self._hint_label.setGeometry(
                0, 0, self.viewport().width(), self.viewport().height()
            )



# formerly workflow_cache.py

    # --- Compare (pinned Before + wipe) ---
    #
    # The Before is drawn in drawForeground over the current image, mapped onto
    # the current image's rectangle by width (same rule as the zoom lock), so a
    # 1k Before lines up with its 2k upscale. Left of the bar = Before, right =
    # current. Holding right mouse shows the whole Before.

    def set_before(self, pixmap: QPixmap | None, name: str = ""):
        self._before_pixmap = pixmap if (pixmap is not None and not pixmap.isNull()) else None
        self._before_name = name if self._before_pixmap is not None else ""
        self._before_lod = None
        if self._before_pixmap is None:
            self._wipe_on = False
            self._peek = False
        else:
            self._schedule_lod_check()
        self._update_before_label()
        self.viewport().update()

    def has_before(self) -> bool:
        return self._before_pixmap is not None

    def set_wipe(self, on: bool):
        self._wipe_on = bool(on) and self._before_pixmap is not None
        if not self._wipe_on:
            self._wipe_drag = False
            self.viewport().unsetCursor()
        self._update_before_label()
        self.viewport().update()

    def wipe_on(self) -> bool:
        return self._wipe_on

    def _before_scene_rect(self) -> QRectF | None:
        """Where the Before sits in the scene: current image's left/top/width."""
        if self._before_pixmap is None or self.image_item is None:
            return None
        cur = self.image_item.sceneBoundingRect()
        bw, bh = self._before_pixmap.width(), self._before_pixmap.height()
        if bw <= 0 or cur.width() <= 0:
            return None
        return QRectF(cur.left(), cur.top(), cur.width(), cur.width() * bh / bw)

    def _image_vp_span(self):
        """Current image's left and right edges in viewport x."""
        if self.image_item is None:
            return None
        cur = self.image_item.sceneBoundingRect()
        return self.mapFromScene(cur.topLeft()).x(), self.mapFromScene(cur.topRight()).x()

    def _wipe_vp_x(self) -> float | None:
        span = self._image_vp_span()
        if span is None:
            return None
        return span[0] + (span[1] - span[0]) * self._wipe_frac

    def _near_wipe_bar(self, x: float) -> bool:
        if not (self._wipe_on and self._before_pixmap is not None) or self._peek:
            return False
        bx = self._wipe_vp_x()
        return bx is not None and abs(x - bx) <= _WIPE_GRAB_PX

    def _update_before_lod(self, scale: float):
        """Low-zoom resample of the Before, same reason as the main image's LOD."""
        dest = self._before_scene_rect()
        if dest is None or scale >= self._LOD_THRESHOLD:
            self._before_lod = None
            return
        dpr = self.devicePixelRatioF()
        tw = max(1, round(dest.width() * scale * dpr))
        th = max(1, round(dest.height() * scale * dpr))
        if self._before_lod is not None and (self._before_lod.width(), self._before_lod.height()) == (tw, th):
            return
        self._before_lod = self._before_pixmap.scaled(
            tw, th, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.viewport().update()

    def drawForeground(self, painter: QPainter, rect):
        super().drawForeground(painter, rect)
        if self._before_pixmap is None or self.image_item is None:
            return
        if not (self._wipe_on or self._peek):
            return
        dest = self._before_scene_rect()
        if dest is None:
            return
        cur = self.image_item.sceneBoundingRect()
        src_pix = self._before_pixmap
        if self._before_lod is not None:
            src_pix = self._before_lod

        painter.save()
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if not self._peek:
            bar_x = cur.left() + cur.width() * self._wipe_frac
            far = 1e7
            painter.setClipRect(QRectF(-far, -far, bar_x + far, 2 * far))
        # Black under the Before so a shorter Before doesn't show the current through
        painter.fillRect(cur, Qt.black)
        painter.drawPixmap(dest, src_pix, QRectF(src_pix.rect()))
        painter.restore()

        if self._peek:
            return
        # Bar + handle in viewport pixels
        bx = self._wipe_vp_x()
        if bx is None:
            return
        vp = self.viewport().rect()
        painter.save()
        painter.resetTransform()
        x = int(bx) + 0.5          # pixel centre: crisp 1 px line
        painter.setPen(QPen(QColor(WIPE_BAR), 1))
        painter.drawLine(QPointF(x, vp.top()), QPointF(x, vp.bottom() + 1))
        # Handle: small hollow green square with a red dot, slides along the bar
        hy = int(vp.height() * self._handle_frac_y) + 0.5
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(_WIPE_HANDLE_GREEN), 1))
        painter.drawRect(QRectF(x - 9, hy - 9, 18, 18))
        painter.fillRect(QRectF(x - 2.5, hy - 2.5, 5, 5), QColor(_WIPE_HANDLE_RED))
        painter.restore()

    def _set_handle_y(self, y: float):
        h = self.viewport().height()
        if h > 0:
            self._handle_frac_y = min(1.0, max(0.0, y / h))

    def _update_before_label(self):
        show = self._before_pixmap is not None and (self._wipe_on or self._peek)
        if not show:
            if self._before_label is not None:
                self._before_label.hide()
            return
        if self._before_label is None:
            lbl = QLabel(self.viewport())
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
            self._before_label = lbl
        lbl = self._before_label
        lbl.setStyleSheet(
            f"color: white; background-color: rgba(0,0,0,160); border-left: 3px solid {WIPE_BLUE};"
            f" padding: {self._spx(3)}px {self._spx(8)}px;"
            f" font: bold {self._spx(12)}px 'Courier New';"
        )
        lbl.setText(("BEFORE (whole frame): " if self._peek else "BEFORE: ") + self._before_name)
        lbl.adjustSize()
        lbl.show()
        lbl.raise_()
        self._reposition_before_label()

    def _reposition_before_label(self):
        lbl = self._before_label
        if lbl is None or not lbl.isVisible():
            return
        margin = 12
        # Top left, unless the wedge overlay lives there
        if self._wedge_corner == "top_left" and self._overlay_label is not None and self._overlay_label.isVisible():
            lbl.move(self.viewport().width() - lbl.width() - margin, margin)
        else:
            lbl.move(margin, margin)


class WorkflowCache:
    """Manages caching of PNG workflow data with LRU eviction"""
    
    def __init__(self, max_size=50):
        self.cache = {}  # file_path -> parsed_workflow_json
        self.access_order = []  # Track usage for LRU
        self.max_size = max_size
    
    def get(self, file_path, parser_func=None):
        """Get workflow data, parse if not cached"""
        if file_path in self.cache:
            # Move to front (most recently used)
            self.access_order.remove(file_path)
            self.access_order.append(file_path)
            return self.cache[file_path]
        
        # Parse if parser provided and not in cache
        if parser_func:
            workflow_data = parser_func(file_path)
            self.put(file_path, workflow_data)
            return workflow_data
        
        return None
    
    def put(self, file_path, workflow_data):
        """Cache workflow data with LRU eviction"""
        # If cache full, remove least recently used
        if len(self.cache) >= self.max_size:
            lru_file = self.access_order.pop(0)
            del self.cache[lru_file]
        
        # Add new entry
        self.cache[file_path] = workflow_data
        self.access_order.append(file_path)
    
    def clear(self):
        self.cache.clear()
        self.access_order.clear()

