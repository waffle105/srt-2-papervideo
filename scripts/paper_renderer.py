"""Deterministic premultiplied-alpha paper layers, shared by preview and export."""
from pathlib import Path
import math
import cv2
import numpy as np


def read_image(path):
    value = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    if value is None:
        raise ValueError('无法读取图片：'+str(path))
    return value


def composite(frame, tile, cx, cy, scale, angle):
    """Warp a small premultiplied BGRA tile into a bounded canvas ROI."""
    h, w = tile.shape[:2]
    matrix = cv2.getRotationMatrix2D((w/2, h/2), angle, scale)
    matrix[:, 2] += [cx-w/2, cy-h/2]
    corners = np.array([[0, 0, 1], [w, 0, 1], [w, h, 1], [0, h, 1]]) @ matrix.T
    x0, y0 = np.floor(corners.min(axis=0)-2).astype(int)
    x1, y1 = np.ceil(corners.max(axis=0)+2).astype(int)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(frame.shape[1], x1), min(frame.shape[0], y1)
    if x1 <= x0 or y1 <= y0:
        return
    matrix[:, 2] -= [x0, y0]
    warped = cv2.warpAffine(tile, matrix, (x1-x0, y1-y0), flags=cv2.INTER_LINEAR)
    roi = frame[y0:y1, x0:x1]
    roi[:] = warped[:, :, :3] + roi*(1-warped[:, :, 3:4])


class PaperRenderer:
    def __init__(self, root, cfg, width):
        self.cfg = cfg
        self.w = width
        self.h = round(width*cfg['canvas']['height']/cfg['canvas']['width']/2)*2
        self.sx = width/cfg['canvas']['width']
        self.sy = self.h/cfg['canvas']['height']
        background = read_image(Path(root)/cfg['backgroundImage'])
        if background.ndim == 2:
            background = cv2.cvtColor(background, cv2.COLOR_GRAY2BGR)
        if background.shape[2] == 4:
            background = background[:, :, :3]
        self.background = cv2.resize(background, (self.w, self.h), interpolation=cv2.INTER_AREA)
        self.items = []
        for element in cfg['elements']:
            image = read_image(Path(root)/element['imageFile'])
            alpha = image[:, :, 3:4].astype(np.float32)/255
            image = np.concatenate([image[:, :, :3].astype(np.float32)*alpha, alpha], axis=2)
            region = element['region']
            size = (max(1, round(region['width']*self.sx)), max(1, round(region['height']*self.sy)))
            image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
            shadow = element.get('shadow', {})
            blur = shadow.get('blurPx', 5)*self.sx
            dx = shadow.get('offsetX', 2)*self.sx
            dy = shadow.get('offsetY', 4)*self.sy
            opacity = shadow.get('opacity', .16)
            pad = math.ceil(blur*3+max(abs(dx), abs(dy)))+2
            tile = np.zeros((size[1]+pad*2, size[0]+pad*2, 4), np.float32)
            tile[pad:pad+size[1], pad:pad+size[0]] = image
            shadow_alpha = cv2.warpAffine(tile[:, :, 3], np.float32([[1, 0, dx], [0, 1, dy]]), (tile.shape[1], tile.shape[0]))
            if blur > 0:
                shadow_alpha = cv2.GaussianBlur(shadow_alpha, (0, 0), max(.1, blur))
            shadow_alpha *= opacity
            # Neutral dark paper shadow underneath, never a baked rectangular halo.
            back = np.dstack([shadow_alpha*35]*3+[shadow_alpha])
            packed = tile+back*(1-tile[:, :, 3:4])
            self.items.append((element, tile, packed))

    def frame(self, t):
        frame = self.background.astype(np.float32).copy()
        for e, tile, packed in self.items:
            reveal = e['reveal']
            p = min(1., max(0., (t-reveal['startMs'])/reveal['durationMs']))
            if p <= 0:
                continue
            ease = 1-(1-p)**3
            r = e['region']
            cx = (r['x']+r['width']/2)*self.sx
            cy = (r['y']+r['height']/2)*self.sy
            scale, angle = 1., e.get('rotationDeg', 0)
            style = reveal.get('style', 'paste')
            layer = packed
            if style == 'paste':
                scale = .94+.06*ease
                angle += 3*(1-ease)
                cy -= 12*self.sy*(1-ease)
                layer = packed*min(1, p/.22)
            elif style == 'slide':
                distance = reveal.get('distancePx', 60)
                direction = reveal.get('direction', 'up')
                dx, dy = {'up': (0, 1), 'down': (0, -1), 'left': (1, 0), 'right': (-1, 0)}[direction]
                cx += dx*distance*self.sx*(1-ease)
                cy += dy*distance*self.sy*(1-ease)
                layer = packed*min(1, p/.22)
            elif style == 'uncover' and p < 1:
                # Stable fibrous reveal edge; original asset supplies the torn outer edge.
                hh, ww = tile.shape[:2]
                yy = np.arange(hh, dtype=np.float32)[:, None]
                xx = np.arange(ww, dtype=np.float32)[None, :]
                rough = (np.sin(yy*.13+reveal.get('seed', 1))+np.sin(yy*.047))*2*self.sx
                edge = ease*(ww+12*self.sx)-6*self.sx+rough
                mask = np.clip((edge-xx)/max(1., self.sx)+.5, 0, 1)
                layer = packed*mask[:, :, None]
            composite(frame, layer, cx, cy, scale, angle)
        return np.rint(np.clip(frame, 0, 255)).astype(np.uint8)

    def verify(self):
        if not np.array_equal(self.frame(0), self.background):
            raise ValueError('首帧应为完整纯净纸底')
        end = self.cfg['sceneDurationMs']
        if not np.array_equal(self.frame(end-1), self.frame(end)):
            raise ValueError('场景末尾未留静态停留')
        for e, tile, packed in self.items:
            if not np.all(np.isfinite(packed)) or packed[:, :, 3].max() > 1.00001:
                raise ValueError('纸片透明通道或投影无效：'+e['id'])
        return dict(intactPaperBackground=True, rgbaPaperLayers=True,
                    sharedPreviewRenderer=True, stableEnding=True)
