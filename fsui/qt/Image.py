import logging

from fsbc.resources import Resources
from fsui.qt import Qt, QImage, QIcon, QPixmap

logger = logging.getLogger(__name__)


class Image(object):

    NEAREST = 0

    def __init__(self, name="", object=None):
        if object:
            self.qimage = object
        else:
            self.qimage = QImage()

            if hasattr(name, "read"):
                self.qimage.loadFromData(name.read())
            elif name.startswith("pkg://"):
                parts = name.split("/", 3)
                self.qimage.loadFromData(Resources(parts[2]).read(parts[3]))
            else:
                index = name.find(":")
                if index > 1:
                    package, file_ = name.split(":", 1)
                    self.qimage.loadFromData(Resources(package).read(file_))
                else:
                    logger.debug("loading image from %s", name)
                    self.qimage.load(name)

    @property
    def size(self):
        return self.qimage.width(), self.qimage.height()

    def width(self):
        return self.qimage.width()

    def height(self):
        return self.qimage.height()

    @property
    def qpixmap(self):
        return QPixmap(self.qimage)

    @property
    def qicon(self):
        return QIcon(QPixmap(self.qimage))

    def grey_scale(self):
        copy = self.qimage.convertToFormat(
            QImage.Format.Format_ARGB32, Qt.ImageConversionFlag.AutoColor
        )

        # WARNING: this is presumably a bit slow...
        for y in range(self.size[1]):
            for x in range(self.size[0]):
                p = copy.pixel(x, y)

                # ARGB
                a = (p & 0xFF000000) >> 24
                r = (p & 0x00FF0000) >> 16
                g = (p & 0x0000FF00) >> 8
                b = p & 0x000000FF
                v = int(r * 0.299 + g * 0.587 + b * 0.114)
                p = a << 24 | v << 16 | v << 8 | v

                copy.setPixel(x, y, p)
        return Image(object=copy)

    def resize(self, size, filter=1):
        if size == self.size:
            return
        if filter:
            q = Qt.TransformationMode.SmoothTransformation
        else:
            q = Qt.TransformationMode.FastTransformation
        self.qimage = self.qimage.scaled(
            size[0], size[1], Qt.AspectRatioMode.IgnoreAspectRatio, q
        )
