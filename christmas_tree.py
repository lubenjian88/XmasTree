# -*- coding: utf-8 -*-
"""
圣诞树桌面 · Windows 版
- 抓取本机所有应用图标（开始菜单 / 桌面 / 任务栏固定快捷方式）
- 摇晃鼠标触发：图标从桌面网格飞成一颗可旋转的 3D 圣诞树
- 参数面板：图标数量 / 树形 / 旋转 / 透视 / 变形时长 / 摇晃灵敏度 等
"""
import os
import sys
import json
import math
import time
import hashlib
import ctypes
from ctypes import wintypes
import random
import re
from collections import deque

from PySide6.QtCore import (Qt, QTimer, QPointF, QRectF, QSize, QFileInfo,
                            QElapsedTimer, QObject, QPoint, Signal, QAbstractNativeEventFilter, QUrl)
from PySide6.QtGui import (QPainter, QPixmap, QIcon, QImage, QColor, QRadialGradient,
                           QFont, QFontMetrics, QPen, QBrush, QPolygonF, QLinearGradient, QPainterPath,
                           QDesktopServices)
from PySide6.QtWidgets import (QApplication, QWidget, QFileIconProvider, QSystemTrayIcon,
                               QMenu, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QSlider,
                               QCheckBox, QPushButton, QScrollArea, QGroupBox, QFormLayout,
                               QLineEdit, QFrame)

APP_NAME = 'ChristmasTreeDesktop'
TAU = math.pi * 2


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------
def appdata_dir():
    base = os.environ.get('APPDATA') or os.path.expanduser('~')
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def config_path():
    return os.path.join(appdata_dir(), 'config.json')


DEFAULTS = {
    'cfg_version': 5,
    # 图标
    'max_icons': 200,
    'grid_cols': 16,
    'grid_icon_size': 52,
    'tree_icon_size': 38,
    'show_labels': True,
    # 位置
    'offset_x': 0,
    'offset_y': 0,
    # 树形与旋转
    'tree_height': 720,
    'tree_radius': 300,
    'tree_layers': 12,
    'stump_height': 0.16,
    'stump_width': 1.0,
    'stump_flare': 0.55,
    'stump_density': 1.0,
    'stump_pt_size': 1.0,
    'stump_alpha': 1.0,
    'layer_twist': 0.42,
    'rot_speed': 30.0,
    'perspective': 900,
    'mouse_follow': 26,
    'mouse_follow_y': 8,
    'mouse_follow_speed': 5.0,
    # 动画与氛围
    'morph_duration': 1.4,
    'stagger': 0.35,
    'dim': 0.45,
    'glow': 0.4,
    'snow_count': 60,
    # 自定义文案（粒子）
    'text': 'Merry Christmas',
    'text_size': 72,
    'text_x': 50,
    'text_y': 90,
    'text_alpha': 0.85,
    'text_pt_size': 1.0,
    'text_density': 1.0,
    'text_soft': 0.75,
    'text_twinkle': 0.45,
    # 鼠标摇晃触发
    'shake_reversals': 4,
    'shake_window': 700,
    'shake_min_dist': 8,
    'shake_swing': 50,
    'trigger_shake': True,
    'trigger_hotkey': True,
    'hotkey': 'Ctrl+Alt+Shift+T',
    # 其他
    'always_on_top': False,
}

PARAM_GROUPS = [
    ('图标', [
        ('max_icons', '最大图标数量', 10, 400, 1, '{}'),
        ('tree_icon_size', '树上图标大小', 10, 72, 1, '{} px'),
        ('show_labels', '桌面显示应用名称', 'bool', None, None, None),
    ]),
    ('位置', [
        ('offset_x', '水平位置', -50, 50, 1, '{}%'),
        ('offset_y', '垂直位置', -50, 50, 1, '{}%'),
    ]),
    ('自定义文案（粒子）', [
        ('text', '文案内容', 'str', None, None, None),
        ('text_size', '字号', 18, 320, 1, '{} px'),
        ('text_x', '水平位置', 0, 100, 1, '{}%'),
        ('text_y', '垂直位置', 10, 96, 1, '{}%'),
        ('text_alpha', '亮度', 0.0, 1.0, 0.02, '{:.2f}'),
        ('text_pt_size', '粒子大小', 0.5, 2.5, 0.05, '{:.2f}×'),
        ('text_density', '粒子密度', 0.5, 2.0, 0.05, '{:.2f}×'),
        ('text_soft', '边缘柔化', 0.0, 1.0, 0.02, '{:.2f}'),
        ('text_twinkle', '闪烁强度', 0.0, 1.0, 0.02, '{:.2f}'),
    ]),
    ('树形与旋转', [
        ('tree_height', '树高度', 240, 860, 4, '{} px'),
        ('tree_radius', '树底半径', 80, 460, 4, '{} px'),
        ('tree_layers', '层数', 4, 24, 1, '{}'),
        ('layer_twist', '层间错位', 0.0, 1.2, 0.02, '{:.2f}'),
        ('rot_speed', '旋转速度', 0, 180, 1, '{} °/s'),
        ('perspective', '透视焦距', 400, 2400, 20, '{}'),
        ('mouse_follow', '水平跟随角度（0=关闭）', 0, 60, 1, '{}°'),
        ('mouse_follow_y', '垂直跟随角度（0=关闭）', 0, 40, 1, '{}°'),
        ('mouse_follow_speed', '跟随灵敏度', 1.0, 20.0, 0.5, '{:.1f}'),
    ]),
    ('粒子树桩', [
        ('stump_height', '树桩高度（0=隐藏）', 0.0, 0.32, 0.01, '{:.2f}'),
        ('stump_width', '树桩粗细', 0.4, 2.0, 0.02, '{:.2f}×'),
        ('stump_flare', '根部外扩', 0.0, 2.0, 0.05, '{:.2f}'),
        ('stump_density', '粒子密度', 0.3, 2.5, 0.05, '{:.2f}×'),
        ('stump_pt_size', '粒子大小', 0.5, 2.5, 0.05, '{:.2f}×'),
        ('stump_alpha', '粒子亮度', 0.2, 1.0, 0.02, '{:.2f}'),
    ]),
    ('动画与氛围', [
        ('morph_duration', '变形时长', 0.3, 4.0, 0.1, '{:.1f} s'),
        ('stagger', '错峰延迟', 0.0, 0.8, 0.02, '{:.2f}'),
        ('dim', '背景压暗', 0.0, 0.9, 0.02, '{:.2f}'),
        ('snow_count', '雪花数量', 0, 200, 5, '{}'),
    ]),
    ('鼠标摇晃触发', [
        ('trigger_shake', '启用鼠标摇晃触发', 'bool', None, None, None),
        ('shake_reversals', '灵敏度（反向次数）', 2, 10, 1, '{}'),
        ('shake_swing', '单次摆动距离', 20, 200, 2, '{} px'),
    ]),
    ('全局快捷键', [
        ('trigger_hotkey', '启用快捷键触发', 'bool', None, None, None),
        ('hotkey', '触发快捷键（点击后按下键盘自动选择，Esc 取消）', 'hotkey', None, None, None),
    ]),
    ('其他', [
        ('always_on_top', '窗口始终置顶（关=贴在桌面层）', 'bool', None, None, None),
    ]),
]


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(config_path(), 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict):
            # 永远记住用户调过的参数：已保存的一律沿用，只对新增参数用默认值
            for k in DEFAULTS:
                if k == 'cfg_version':
                    continue
                if k not in data:
                    continue
                v = data[k]
                if isinstance(DEFAULTS[k], bool):
                    if isinstance(v, bool):
                        cfg[k] = v
                elif isinstance(DEFAULTS[k], (int, float)):
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        cfg[k] = v
                elif isinstance(DEFAULTS[k], str):
                    if isinstance(v, str):
                        cfg[k] = v
        cfg['cfg_version'] = DEFAULTS['cfg_version']
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(config_path(), 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def ease_in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def clamp(v, a, b):
    return a if v < a else (b if v > b else v)


def layer_counts(n, layers):
    """按半径面积把 n 个图标分配到 layers 层，每层至少 1 个"""
    layers = max(1, min(layers, n))
    weights = [(k + 0.5) / layers for k in range(layers)]
    total = sum(weights)
    raw = [w / total * n for w in weights]
    counts = [max(1, int(math.floor(x))) for x in raw]
    diff = n - sum(counts)
    if diff > 0:
        order = sorted(range(layers), key=lambda i: -(raw[i] - math.floor(raw[i])))
        i = 0
        while diff > 0:
            counts[order[i % layers]] += 1
            diff -= 1
            i += 1
    elif diff < 0:
        order = sorted(range(layers), key=lambda i: -counts[i])
        i = 0
        while diff < 0:
            k = order[i % layers]
            if counts[k] > 1:
                counts[k] -= 1
                diff += 1
            i += 1
    return counts


# ----------------------------------------------------------------------------
# 全局鼠标位置
# ----------------------------------------------------------------------------
user32 = ctypes.windll.user32


class POINT(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


def get_cursor():
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


# ----------------------------------------------------------------------------
# 应用图标库（来源：桌面图标优先 + 借用已安装应用图标，见 winicons.py）
# ----------------------------------------------------------------------------
import winicons
import desktop


class IconLibrary:
    def __init__(self):
        self.dir = appdata_dir()
        self.cache = os.path.join(self.dir, 'icons')
        os.makedirs(self.cache, exist_ok=True)
        self.manifest_path = os.path.join(self.dir, 'icons.json')
        self.items = []          # [(name, QPixmap)]
        self.source = 'cache'

    def _fingerprint(self):
        try:
            names = [p.lower() for _, p in winicons.list_desktop()]
            return hashlib.md5(('|'.join(names)).encode('utf-8', 'ignore')).hexdigest()
        except Exception:
            return ''

    def load(self, force=False):
        fp = self._fingerprint()
        if not force and os.path.isfile(self.manifest_path):
            try:
                with open(self.manifest_path, 'r', encoding='utf-8') as f:
                    man = json.load(f)
                if not isinstance(man, dict) or man.get('v') != 3 or man.get('fp') != fp:
                    raise ValueError('stale')
                items = []
                for e in man.get('entries', []):
                    png = os.path.join(self.cache, e.get('png', ''))
                    if not os.path.isfile(png):
                        raise FileNotFoundError(png)
                    pm = QPixmap(png)
                    if pm.isNull():
                        raise ValueError('bad png')
                    items.append((e.get('name', 'App'), pm))
                if items:
                    self.items = items
                    self.source = 'cache'
                    return
            except Exception:
                pass
        self.rescan()

    def rescan(self):
        winicons.com_init()
        try:
            raw = winicons.load_icons(max_total=260)
        except Exception:
            raw = []
        entries, items = [], []
        for name, pm, guest in raw:
            if pm is None or pm.isNull() or pm.width() < 8:
                continue
            h = hashlib.md5((name + '|' + ('g' if guest else 'd')).encode('utf-8', 'ignore')).hexdigest()[:16]
            fn = h + '.png'
            try:
                pm.save(os.path.join(self.cache, fn), 'PNG')
            except Exception:
                pass
            entries.append({'name': name, 'png': fn, 'guest': bool(guest)})
            items.append((name, pm))
        try:
            with open(self.manifest_path, 'w', encoding='utf-8') as f:
                json.dump({'v': 3, 'fp': self._fingerprint(), 'entries': entries}, f, ensure_ascii=False)
        except Exception:
            pass
        keep = set(e['png'] for e in entries)
        for f in os.listdir(self.cache):
            if f not in keep:
                try:
                    os.remove(os.path.join(self.cache, f))
                except Exception:
                    pass
        self.items = items if items else self.fallback_items()
        self.source = 'scan'

    @staticmethod
    def fallback_items():
        """一个图标都取不到时的兜底图标"""
        items = []
        palette = [('#ff9a62', '#f0435c'), ('#5fb0ff', '#2563eb'), ('#57e391', '#12a86b'),
                   ('#b58cff', '#7c3aed'), ('#ffd166', '#f59e0b'), ('#ff86dd', '#c026d3'),
                   ('#46dcf7', '#0891b2'), ('#fc9b3c', '#dc2626')]
        for i in range(48):
            pm = QPixmap(128, 128)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)
            c1, c2 = palette[i % len(palette)]
            g = QLinearGradient(0, 0, 128, 128)
            g.setColorAt(0, QColor(c1))
            g.setColorAt(1, QColor(c2))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(6, 6, 116, 116, 28, 28)
            f = QFont('Segoe UI', 54)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 235))
            p.drawText(QRectF(0, 0, 128, 128), Qt.AlignCenter, chr(65 + i % 26))
            p.end()
            items.append(('应用 %d' % (i + 1), pm))
        return items


def make_glow(pm):
    """根据图标平均色生成一张 64x64 的柔和光晕"""
    img = pm.toImage().scaled(10, 10)
    r = g = b = 0
    cnt = 0
    for y in range(10):
        for x in range(10):
            c = img.pixelColor(x, y)
            if c.alpha() > 40:
                r += c.red(); g += c.green(); b += c.blue(); cnt += 1
    if cnt:
        r //= cnt; g //= cnt; b //= cnt
    else:
        r, g, b = 140, 200, 255
    out = QPixmap(64, 64)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing, True)
    grad = QRadialGradient(32, 32, 32)
    grad.setColorAt(0.0, QColor(r, g, b, 190))
    grad.setColorAt(0.35, QColor(r, g, b, 90))
    grad.setColorAt(1.0, QColor(r, g, b, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(grad))
    p.drawEllipse(0, 0, 64, 64)
    p.end()
    return out


# ----------------------------------------------------------------------------
# 覆盖层（全屏透明、鼠标穿透、置顶）
# ----------------------------------------------------------------------------
SNOW = [(random.random(), random.random(), 0.02 + random.random() * 0.06,
         random.uniform(0.7, 2.6), random.random(), random.random()) for _ in range(220)]


LIGHT_COLORS = ['#ff4d5e', '#ffd166', '#4dd2ff', '#7dff9b', '#ff8ae2', '#ffffff', '#ffa64d']
TEXT_COLORS = ['#fff3c4', '#ffe08a', '#ffd166', '#bfe3ff', '#ffb3d9', '#b8ffd8']
NEEDLE_COLORS = ['#eaf6ff', '#cfe9ff', '#b8f0d8', '#8fe3b8', '#ffffff', '#a9d8ff']

_glow_cache = {}


def _hex_rgb(h):
    h = h.lstrip('#')
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def glow_pixmap(color):
    pm = _glow_cache.get(color)
    if pm is not None:
        return pm
    r, g, b = _hex_rgb(color)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing, True)
    grad = QRadialGradient(32, 32, 32)
    grad.setColorAt(0.0, QColor(r, g, b, 255))
    grad.setColorAt(0.18, QColor(r, g, b, 204))
    grad.setColorAt(0.45, QColor(r, g, b, 56))
    grad.setColorAt(1.0, QColor(r, g, b, 0))
    qp.setPen(Qt.NoPen)
    qp.setBrush(QBrush(grad))
    qp.drawEllipse(0, 0, 64, 64)
    qp.end()
    _glow_cache[color] = pm
    return pm


_u32 = ctypes.windll.user32
_u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_u32.FindWindowW.restype = wintypes.HWND
_u32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
_u32.FindWindowExW.restype = wintypes.HWND
_u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u32.SetWindowPos.restype = wintypes.BOOL

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010


def _find_desktop_host():
    """装着桌面图标的顶层窗口（Progman 或某个 WorkerW）"""
    progman = _u32.FindWindowW('Progman', None)
    if progman and _u32.FindWindowExW(progman, None, 'SHELLDLL_DefView', None):
        return progman
    w = None
    for _ in range(200):
        w = _u32.FindWindowExW(None, w, 'WorkerW', None)
        if not w:
            break
        if _u32.FindWindowExW(w, None, 'SHELLDLL_DefView', None):
            return w
    return None


HOTKEY_ID = 0xC7E5
HK_MODS = {'ctrl': 2, 'control': 2, 'alt': 1, 'shift': 4, 'win': 8, 'meta': 8}
HK_KEYS = {'space': 0x20, 'enter': 0x0D, 'return': 0x0D, 'esc': 0x1B, 'escape': 0x1B, 'tab': 0x09,
           'backspace': 0x08, 'delete': 0x2E, 'del': 0x2E, 'insert': 0x2D, 'home': 0x24, 'end': 0x23,
           'pageup': 0x21, 'pagedown': 0x22, 'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27,
           '`': 0xC0, '-': 0xBD, '=': 0xBB, '[': 0xDB, ']': 0xDD, '\\': 0xDC, ';': 0xBA, "'": 0xDE,
           ',': 0xBC, '.': 0xBE, '/': 0xBF}

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL


def parse_hotkey(text):
    """'Ctrl+Alt+T' -> (mods|MOD_NOREPEAT, vk)，无效返回 None"""
    txt = (text or '').strip()
    if not txt:
        return None
    parts = [p.strip() for p in txt.replace(' ', '').split('+') if p.strip()]
    mods = 0
    vk = None
    for p in parts:
        low = p.lower()
        if low in HK_MODS:
            mods |= HK_MODS[low]
        elif len(p) == 1 and ('a' <= low <= 'z' or '0' <= low <= '9'):
            vk = ord(low.upper())
        elif re.fullmatch(r'[fF]\d{1,2}', p):
            n = int(p[1:])
            if 1 <= n <= 24:
                vk = 0x6F + n
        elif low in HK_KEYS:
            vk = HK_KEYS[low]
    if vk is None:
        return None
    return mods | 0x4000, vk


class MSG(ctypes.Structure):
    _fields_ = [('hwnd', wintypes.HWND), ('message', wintypes.UINT), ('wParam', ctypes.c_size_t),
                ('lParam', ctypes.c_ssize_t), ('time', wintypes.DWORD), ('pt', wintypes.POINT),
                ('lPrivate', wintypes.DWORD)]


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl

    def nativeEventFilter(self, eventType, message):
        try:
            et = bytes(eventType)
            if et in (b'windows_generic_MSG', b'windows_dispatcher_MSG'):
                msg = MSG.from_address(int(message))
                if msg.message == 0x0312 and int(msg.wParam) == HOTKEY_ID:
                    self.ctrl.trigger()
                    return True, 0
        except Exception:
            pass
        return False, 0


class Overlay(QWidget):
    """桌面舞台：壁纸遮罩盖住真实图标，副本图标按真实位置摆放，粒子圣诞树在前"""

    def __init__(self, ctrl):
        super().__init__(None)
        self.ctrl = ctrl
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        self._pw = 0
        self._ph = 0
        self._snow_n = -1
        self.snow_front = []
        self.snow_back = []
        self.sparks = []
        self.needles = []
        self.lights = []
        self.fill = []
        self.stump = []
        self._stump_d = -1.0
        self.curtain = None          # 壁纸遮罩（盖住真实桌面图标）
        self.grid_items = []         # [(name, pm, gx, gy, gsize)] 真实桌面图标
        self.text_parts = []         # 文案粒子 [(dx, dy, phase, speed, size, bx, ry, colorIdx)]
        self._text_key = None
        self.grid_size = 48.0
        self._press = False
        self._lx = 0.0
        self._moved = 0.0
        self._drag_v = 0.0       # 拖动瞬时角速度（rad/s），用于松手后的惯性
        self._last_move_t = 0.0
        self._build_particles()
        self.apply_flags()

    def apply_flags(self):
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        if self.ctrl.cfg.get('always_on_top', False):
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags |= Qt.WindowStaysOnBottomHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

    def show_overlay(self):
        scr = QApplication.primaryScreen()
        if scr is None:
            return
        geo = scr.geometry()
        self.setGeometry(geo)
        self._load_desktop_scene(geo, scr.devicePixelRatio() or 1.0)
        self.show()
        self._pin_layer()

    def _pin_layer(self):
        """贴到桌面图标正上方、普通窗口之下（除非用户要求置顶）"""
        if self.ctrl.cfg.get('always_on_top', False):
            return
        try:
            hwnd = int(self.winId())
            host = _find_desktop_host()
            after = host if host else wintypes.HWND(1)   # 1 = HWND_BOTTOM
            _u32.SetWindowPos(wintypes.HWND(hwnd), after, 0, 0, 0, 0,
                              SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        except Exception:
            pass

    # ---------------- 真实桌面图标 + 壁纸遮罩 ----------------
    def _load_desktop_scene(self, geo, dpr):
        self.curtain = None
        self.grid_items = []
        self.grid_size = 48.0
        try:
            items, origin, rect = desktop.desktop_view_items()
        except Exception:
            items, origin, rect = None, (0, 0), None
        if not items:
            return
        try:
            pm = desktop.compose_wallpaper(int(geo.width() * dpr), int(geo.height() * dpr))
            if pm is not None and not pm.isNull():
                pm.setDevicePixelRatio(dpr)
                self.curtain = pm
        except Exception:
            self.curtain = None
        isize = float(desktop.desktop_icon_size())
        self.grid_size = isize
        try:
            winicons.com_init()
        except Exception:
            pass
        for it in items:
            key = it.get('key') or ''
            pm = None
            try:
                pm = winicons.path_icon(key, 128, True) if key else None
            except Exception:
                pm = None
            if pm is None or pm.isNull():
                continue
            gx = (it['x'] + origin[0]) / dpr + isize / 2.0
            gy = (it['y'] + origin[1]) / dpr + isize / 2.0
            self.grid_items.append((it.get('name', ''), pm, gx, gy, isize))

    # ---------------- 鼠标：拖动旋转，单击收回 ----------------
    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        self._press = True
        self._lx = ev.position().x()
        self._moved = 0.0
        self._drag_v = 0.0
        self._last_move_t = time.monotonic()
        self.ctrl.spin = 0.0
        if self.ctrl.state in ('morph_in', 'tree'):
            self.spawn_burst(ev.position().x(), ev.position().y())

    def mouseMoveEvent(self, ev):
        if not self._press:
            return
        now = time.monotonic()
        dx = ev.position().x() - self._lx
        self._lx = ev.position().x()
        self._moved += abs(dx)
        ang = dx * 0.0085
        self.ctrl.rot += ang
        dtm = max(1e-3, min(0.08, now - self._last_move_t))
        self._last_move_t = now
        # 指数平滑瞬时角速度，滤掉鼠标抖动
        self._drag_v = self._drag_v * 0.45 + (ang / dtm) * 0.55

    def mouseReleaseEvent(self, ev):
        if not self._press:
            return
        self._press = False
        # 松手前仍在快速拖动 → 把速度交给惯性；停住再松手则不转
        if time.monotonic() - self._last_move_t < 0.09:
            self.ctrl.spin = clamp(self._drag_v, -14.0, 14.0)
        else:
            self.ctrl.spin = 0.0
        self._drag_v = 0.0
        # 单击不再收起圣诞树：只有再次摇晃鼠标（或按快捷键 / 右键菜单）才恢复

    # ---------------- 文案粒子：把文字栅格化成粒子点阵 ----------------
    def _ensure_text(self, W, H):
        cfg = self.ctrl.cfg
        txt = str(cfg.get('text', '') or '').strip()
        size = int(cfg.get('text_size', 72))
        dens = clamp(float(cfg.get('text_density', 1.0)), 0.4, 2.5)
        soft = clamp(float(cfg.get('text_soft', 0.75)), 0.0, 1.0)
        key = (txt, size, W, H, round(dens, 2), round(soft, 2))
        if key == self._text_key:
            return
        self._text_key = key
        self.text_parts = []
        if not txt:
            return
        font = QFont('Segoe UI')
        font.setPixelSize(max(10, size))
        font.setBold(True)
        fm = QFontMetrics(font)
        tw = fm.horizontalAdvance(txt)
        maxw = W * 0.92
        if tw > maxw:
            font.setPixelSize(max(10, int(size * maxw / tw)))
            fm = QFontMetrics(font)
            tw = fm.horizontalAdvance(txt)
        th = fm.height()
        img = QImage(max(8, tw + 6), max(8, th + 6), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        pp = QPainter(img)
        pp.setRenderHint(QPainter.Antialiasing, True)
        pp.setFont(font)
        pp.setPen(QColor(255, 255, 255))
        pp.drawText(img.rect(), Qt.AlignCenter, txt)
        pp.end()
        base_step = 2 if size <= 52 else (3 if size <= 110 else (4 if size <= 220 else 5))
        step = max(2, int(round(base_step / dens)))
        cx0 = img.width() / 2.0
        cy0 = img.height() / 2.0
        parts = []
        # 柔化阈值：soft=0 时只取实心部分（硬边）；soft=1 时一直取到很淡的边缘
        thr = 108.0 * (1.0 - soft) + 30.0 * soft
        for y in range(1, img.height() - 1, step):
            for x in range(1, img.width() - 1, step):
                av = img.pixelColor(x, y).alpha()
                if av < thr:
                    continue
                af = clamp((av - thr) / max(1.0, 235.0 - thr), 0.0, 1.0)
                # 边缘粒子：出现概率更低、尺寸更小、更淡、位置略微散开（受“边缘柔化”控制）
                keep = 1.0 - soft * (1.0 - (0.22 + 0.78 * af))
                if random.random() > keep:
                    continue
                jit = step * 0.95 * soft
                jx = (random.random() - 0.5) * jit
                jy = (random.random() - 0.5) * jit
                sz_base = 1.30 + 1.60 * random.random()
                szf = sz_base * (1.0 - soft * (1.0 - (0.54 + 0.46 * af)))
                aop = 1.0 - soft * (1.0 - (0.28 + 0.72 * af))
                parts.append((x - cx0 + jx, y - cy0 + jy,
                              random.random() * TAU, 0.6 + 1.7 * random.random(),
                              szf, random.random(), random.random(),
                              random.randrange(len(TEXT_COLORS)), aop))
        if len(parts) > 6000:
            random.shuffle(parts)
            parts = parts[:6000]
        self.text_parts = parts

    def _build_stump(self, density):
        """按密度生成树桩粒子：固定随机种子，密度变化时重建但形态保持一致"""
        STUMP_COLORS = ['#ffffff', '#eef5ff', '#d3e2f2', '#b9cde2', '#f8fbff', '#9fb6cf']
        rnd = random.Random(20251225).random
        density = clamp(float(density), 0.2, 3.0)
        stump = []
        n_strands = max(6, int(round(54 * density)))
        n_seg = 6
        for sidx in range(n_strands):
            a0 = (sidx / n_strands) * TAU + (rnd() - 0.5) * 0.05
            kr0 = 0.76 + 0.28 * rnd()
            col = STUMP_COLORS[int(rnd() * len(STUMP_COLORS)) % len(STUMP_COLORS)]
            phase = rnd() * TAU
            speed = 1.0 + 2.0 * rnd()
            for j in range(n_seg):
                tt = (j + rnd() * 0.85) / n_seg
                rj = rnd()
                seg_col = col if rj < 0.72 else STUMP_COLORS[int(rnd() * len(STUMP_COLORS)) % len(STUMP_COLORS)]
                stump.append((tt, a0 + (rnd() - 0.5) * 0.040, kr0 * (0.94 + 0.10 * rnd()),
                              1.3 + 1.5 * rnd(), seg_col, 0.56 + 0.42 * rnd(),
                              phase, speed, 0.12 + 0.22 * rnd()))
        self.stump = stump
        self._stump_d = round(density, 2)

    # ---------------- 粒子数据（归一化锥面坐标，参数变化实时生效） ----------------
    def _build_particles(self):
        rnd = random.random
        T = 10
        needles = []
        for i in range(1200):
            t = int(rnd() * T)
            edge = rnd() ** 0.72
            u = (t + edge) / T
            needles.append((u, rnd() * TAU, (0.76 + 0.30 * edge) * (0.97 + 0.06 * rnd()),
                            1.2 + 1.6 * rnd(), random.choice(NEEDLE_COLORS), 0.5 + 0.5 * rnd(),
                            rnd() * TAU, 1.0 + 2.2 * rnd(), 0.25 + 0.4 * rnd(), False))
        for t in range(T):
            tips = 10 + t * 2
            for kk in range(tips):
                a0 = kk / tips * TAU + t * 0.7 + (rnd() - 0.5) * 0.16
                u = (t + 0.99) / T
                for j in range(3):
                    needles.append((u, a0 + (rnd() - 0.5) * 0.06, 1.02 + 0.07 * rnd(),
                                    1.3 + 1.1 * rnd(), random.choice(NEEDLE_COLORS), 0.55 + 0.45 * rnd(),
                                    rnd() * TAU, 1.2 + 2.2 * rnd(), 0.3 + 0.4 * rnd(), True))
        self.needles = needles

        # 树体内部填充粒子：分布在圆锥体内部（半径按 sqrt 采样，截面均匀），避免空心
        FILL_COLORS = ['#3f9a7c', '#2f7d68', '#57b392', '#2e7f8f', '#4aa487', '#236b5c', '#5fd0aa']
        fill = []
        for i in range(1050):
            u = 0.05 + 0.95 * (rnd() ** 0.55)          # 下宽上窄，底部略密
            a0 = rnd() * TAU
            surf = 0.78 + 0.24 * (rnd() ** 0.72)       # 表面半径系数（与针叶层贴合）
            kr = surf * math.sqrt(rnd()) * 0.95        # 圆截面内均匀分布
            fill.append((u, a0, kr, 1.2 + 1.5 * rnd(), random.choice(FILL_COLORS),
                         0.28 + 0.38 * rnd(), rnd() * TAU, 0.8 + 1.8 * rnd(),
                         0.20 + 0.35 * rnd()))
        self.fill = fill

        lights = []
        G = 84
        for i in range(G):
            u = (i + 0.5) / G
            lights.append((u, u * TAU * 3.2 + 0.5, 1.03, LIGHT_COLORS[i % len(LIGHT_COLORS)],
                           5.0 + 2.4 * rnd(), rnd() * TAU, 1.6 + 2.0 * rnd(), 1.2 + 0.8 * rnd()))
        for t in range(T):
            tips = 5 + ((t * 3) % 4)
            for kk in range(tips):
                a0 = kk / tips * TAU + t * 1.3 + (rnd() - 0.5) * 0.2
                u = (t + 0.97) / T
                lights.append((u, a0, 1.03 + 0.05 * rnd(), random.choice(LIGHT_COLORS),
                               4.4 + 2.2 * rnd(), rnd() * TAU, 1.8 + 2.4 * rnd(), 1.0 + 0.8 * rnd()))
        self.lights = lights

        # 粒子树桩：按“树皮竖纹”组织的白色粒子，沿圆柱面 + 根部外扩分布
        self._build_stump(clamp(float(self.ctrl.cfg.get('stump_density', 1.0)), 0.2, 3.0))

    def _build_snow(self, W, H):
        n = int(self.ctrl.cfg.get('snow_count', 60))
        self._snow_n = n
        sc = clamp(H / 900.0, 0.6, 1.6)
        self.snow_front = []
        self.snow_back = []
        for i in range(max(0, n)):
            self.snow_front.append([random.random() * W, random.random() * H,
                                    (0.7 + 1.9 * random.random()) * sc, 14 + 38 * random.random(),
                                    8 + 18 * random.random(), random.random() * TAU,
                                    0.4 + 0.8 * random.random(), 0.25 + 0.6 * random.random()])
        for i in range(max(0, n * 2)):
            self.snow_back.append([random.random() * W, random.random() * H,
                                   (0.5 + 1.0 * random.random()) * sc, 7 + 15 * random.random(),
                                   4 + 10 * random.random(), random.random() * TAU,
                                   0.25 + 0.55 * random.random(), 0.10 + 0.28 * random.random()])

    def _draw_snow(self, p, flakes, t, a, dt, color):
        if not flakes:
            return
        W, H = self.width(), self.height()
        qc = QColor(color)
        for f in flakes:
            f[1] += f[3] * dt
            f[0] += math.sin(t * f[6] + f[5]) * f[4] * dt
            if f[1] > H + 6:
                f[1] = -6
                f[0] = random.random() * W
            if f[0] < -8:
                f[0] = W + 6
            elif f[0] > W + 8:
                f[0] = -6
            tw = 0.7 + 0.3 * math.sin(t * 1.1 + f[5])
            p.setOpacity(a * f[7] * tw)
            p.setBrush(qc)
            p.drawEllipse(QPointF(f[0], f[1]), f[2], f[2])

    def spawn_burst(self, x, y):
        for i in range(46):
            ang = i / 46.0 * TAU + (random.random() - 0.5) * 0.2
            sp = 60 + 200 * random.random()
            self.sparks.append([x, y, math.cos(ang) * sp, math.sin(ang) * sp - 30, 0.0,
                                0.5 + 0.6 * random.random(), 1.4 + 1.8 * random.random(),
                                random.choice(LIGHT_COLORS)])
        self.sparks.append([x, y, 0.0, 0.0, 0.0, 0.25, 26.0, '#fff6d8'])

    # ---------------- 绘制 ----------------
    def paintEvent(self, ev):
        ctrl = self.ctrl
        cfg = ctrl.cfg
        W, H = self.width(), self.height()
        if W < 20 or H < 20:
            return
        a = ctrl.scene_alpha
        if a <= 0.001:
            return
        prog = clamp(ctrl.progress, 0.0, 1.0)
        t = ctrl.time
        dt = ctrl.dt

        snow_n = int(cfg.get('snow_count', 60))
        if self._pw != W or self._ph != H or self._snow_n != snow_n:
            self._pw, self._ph = W, H
            self._build_snow(W, H)

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        # 0. 背景：壁纸遮罩（盖住真实图标）或透明压暗
        if self.curtain is not None:
            p.setOpacity(a)
            p.drawPixmap(0, 0, self.curtain)
            p.setOpacity(1.0)
        else:
            p.fillRect(0, 0, W, H, QColor(6, 10, 20))
        # 背景压暗：随变形进度渐变压暗（刚出现时保持壁纸原样，成树时最暗）
        dim = float(cfg['dim']) * (prog ** 1.15)
        if dim > 0.002:
            p.fillRect(0, 0, W, H, QColor(3, 6, 14, int(255 * dim * a)))

        # 几何（图标与粒子共用）
        Ht = float(cfg['tree_height'])
        R = float(cfg['tree_radius'])
        sh = clamp(float(cfg.get('stump_height', 0.16)), 0.0, 0.4)
        stump_d = clamp(float(cfg.get('stump_density', 1.0)), 0.2, 3.0)
        if round(stump_d, 2) != self._stump_d:
            self._build_stump(stump_d)
        fitT = min(1.0, (H * 0.86) / max(1.0, Ht * (1.0 + 0.85 * sh)),
                   (W * 0.94) / max(1.0, R * 2 * 1.18))
        Ht *= fitT
        R *= fitT
        f = max(50.0, float(cfg['perspective']))
        cx = W * (0.5 + float(cfg['offset_x']) / 100.0)
        cy = H * (0.53 + float(cfg['offset_y']) / 100.0) - Ht * sh * 0.42
        rot = ctrl.rot + ctrl.follow_x
        pitch = ctrl.follow_y
        cp, spn = math.cos(pitch), math.sin(pitch)

        def proj(lx_, yloc_, lz_):
            """3D 局部坐标 (x, y, z) -> 屏幕坐标 (x, y, 缩放, 旋转后深度)"""
            y2_ = yloc_ * cp - lz_ * spn
            z2_ = yloc_ * spn + lz_ * cp
            sc_ = f / (f + z2_)
            return cx + lx_ * sc_, cy + y2_ * sc_, sc_, z2_

        # 1. 背景飘雪
        p.setPen(Qt.NoPen)
        self._draw_snow(p, self.snow_back, t, a, dt, '#cfe0ff')

        # 2. 树身光晕
        glow_k = float(cfg['glow'])
        if prog > 0.01 and glow_k > 0:
            rad = max(W, H) * 0.46
            g = QRadialGradient(cx, cy, rad)
            g.setColorAt(0.0, QColor(90, 225, 165, int(70 * glow_k * prog * a)))
            g.setColorAt(0.42, QColor(40, 130, 115, int(26 * glow_k * prog * a)))
            g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(0, 0, W, H, QBrush(g))

        # 3. 图标（真实桌面图标优先）
        use_desktop = len(self.grid_items) > 0
        maxn = max(1, int(cfg['max_icons']))
        if use_desktop:
            N = min(len(self.grid_items), maxn)
        else:
            items = ctrl.active_items
            N = len(items)
        if N == 0:
            p.end()
            return

        cols = max(1, int(cfg['grid_cols']))
        rows = max(1, int(math.ceil(N / cols)))
        G = float(cfg['grid_icon_size'])
        stepx = G * 1.42
        stepy = G * 1.66
        fit = min(1.0, (W * 0.94) / (cols * stepx), (H * 0.90) / (rows * stepy))
        G *= fit
        stepx *= fit
        stepy *= fit
        gx0 = W / 2.0 - cols * stepx / 2.0 + stepx / 2.0
        gy0 = H / 2.0 - rows * stepy / 2.0 + stepy / 2.0 - G * 0.15

        L = max(1, int(cfg['tree_layers']))
        counts = layer_counts(N, L)
        stagger = clamp(float(cfg['stagger']), 0.0, 0.85)
        div = max(0.05, 1.0 - stagger)
        tsize = float(cfg['tree_icon_size'])
        twist = float(cfg['layer_twist'])

        draws = []
        idx = 0
        for k in range(len(counts)):
            cnt = counts[k]
            u = (k + 0.5) / len(counts)
            yk = (u - 0.5) * Ht
            rk = R * u
            for j in range(cnt):
                if idx >= N:
                    break
                gl = None
                if use_desktop:
                    name, pm, gx, gy, gsize = self.grid_items[idx]
                else:
                    name, pm, gl = items[idx]
                    gsize = G
                    gx = gx0 + (idx % cols) * stepx
                    gy = gy0 + (idx // cols) * stepy
                delay = stagger * (idx / (N - 1)) if N > 1 else 0.0
                e = (prog - delay) / div
                e = 0.0 if e < 0 else (1.0 if e > 1 else e)
                e = ease_in_out_cubic(e)

                sw = 1.0 if (idx & 1) == 0 else -1.0
                # 飞行途中带一点绕轴旋入，而不是笔直贴过去
                ang = k * twist + j * (TAU / cnt) + rot + (1.0 - e) * 0.85 * sw
                lx = math.cos(ang) * rk
                lz = math.sin(ang) * rk
                tx, ty, sc, z_rot = proj(lx, yk, lz)

                # 二次贝塞尔弧线：控制点偏离直线，形成柔和的抛物线轨迹
                ddx = tx - gx
                ddy = ty - gy
                dist = math.hypot(ddx, ddy) or 1.0
                arc = 0.18 * dist * sw
                mx = (gx + tx) * 0.5 + (-ddy / dist) * arc
                my = (gy + ty) * 0.5 + (ddx / dist) * arc
                ie = 1.0 - e
                x = ie * ie * gx + 2.0 * ie * e * mx + e * e * tx
                y = ie * ie * gy + 2.0 * ie * e * my + e * e * ty

                # 飞行中略微放大再回落（过冲感），落地时稍微歪一下再摆正
                # 透视对尺寸只保留 38%，避免树背面图标缩得过小（27px vs 54px）
                sc_size = 1.0 + (sc - 1.0) * 0.38
                size = (gsize + (tsize * sc_size - gsize) * e) * (1.0 + 0.10 * math.sin(math.pi * e))
                tilt = math.sin(math.pi * e) * 14.0 * sw   # 静止时必须是正的，飞行中才轻微倾斜
                # 前后景透明度：越靠后（z 越大）越透明，越靠前越清晰
                depth = clamp((z_rot + R) / (2 * R), 0.0, 1.0) if R > 0 else 0.5
                op = 1.0 - 0.72 * depth * e

                draws.append((z_rot * e, x, y, size, op, pm, gl, e, name, tilt))
                idx += 1

        # 深度排序：z 大的（在树背面）先画，z 小的（靠近观察者）后画，保证前面图标压住后面图标
        draws.sort(key=lambda d: d[0], reverse=True)

        for z, x, y, size, op, pm, gl, e, name, tilt in draws:
            if gl is not None and e > 0.02 and glow_k > 0:
                gs = size * (1.9 + 0.8 * e)
                p.setOpacity(a * e * glow_k * 0.8 * op)
                p.drawPixmap(QRectF(x - gs / 2, y - gs / 2, gs, gs), gl, QRectF(gl.rect()))
            p.save()
            p.setOpacity(a * op * (1.0 - 0.06 * e))
            p.translate(x, y)
            if abs(tilt) > 0.01:
                p.rotate(tilt)
            p.drawPixmap(QRectF(-size / 2, -size / 2, size, size), pm, QRectF(pm.rect()))
            p.restore()
        p.setOpacity(1.0)

        # 3.5 粒子树桩（纯白色粒子构成，无矢量形状；画在图标之上）
        if prog > 0.01 and sh > 0.005 and self.stump:
            pa0 = a * min(1.0, prog * 1.6)
            p.setPen(Qt.NoPen)
            y_top = Ht / 2.0 - Ht * 0.01
            y_bot = Ht / 2.0 + Ht * sh

            # 根部地面暖光（柔光打底，让树桩“落地”）
            base_y = proj(0.0, y_bot, R * 0.12)[1]
            gp = glow_pixmap('#cfe4ff')
            gw = R * 1.05
            gh = max(64.0, R * 0.40)
            p.setOpacity(0.14 * pa0)
            p.drawPixmap(QRectF(cx - gw / 2.0, base_y - gh / 2.0, gw, gh), gp, QRectF(gp.rect()))
            p.setOpacity(1.0)

            # 树干粒子：按角度做柱面明暗（左前受光更亮、背面更暗）
            sw_ = clamp(float(cfg.get('stump_width', 1.0)), 0.3, 2.5)
            fl_ = clamp(float(cfg.get('stump_flare', 0.55)), 0.0, 2.5)
            ps_ = clamp(float(cfg.get('stump_pt_size', 1.0)), 0.3, 3.0)
            al_ = clamp(float(cfg.get('stump_alpha', 1.0)), 0.05, 1.2)
            for (tt, ang0, kr, sizeF, color, base, ph, sp, tw) in self.stump:
                ang = ang0 + rot
                flare = 1.0 + fl_ * max(0.0, (tt - 0.78) / 0.22) ** 2
                rr = R * (0.098 + 0.045 * tt) * sw_ * flare * kr
                lx = math.cos(ang) * rr
                lz = math.sin(ang) * rr
                xp, yp, sc, _z = proj(lx, y_top + tt * (y_bot - y_top), lz)
                x = xp + math.sin(t * 0.9 + tt * 7.0 + ang0 * 2.0) * 1.2
                y = yp
                light = 0.50 + 0.50 * (0.5 + 0.5 * math.cos(ang - 0.65))
                depth = clamp((_z + R * 0.16) / (R * 0.32), 0.0, 1.0)
                twk = 0.78 + 0.22 * math.sin(t * sp + ph)
                alpha = base * twk * light * (1.0 - 0.35 * depth) * al_
                if alpha <= 0.03:
                    continue
                sz = sizeF * ps_ * (Ht / 720.0) * (0.85 + 0.15 * sc)
                p.setOpacity(min(1.0, alpha * pa0))
                p.fillRect(QRectF(x - sz / 2.0, y - sz / 2.0, sz, sz), QColor(color))
            p.setOpacity(1.0)

        # 4. 粒子层（叠加发光）
        if prog > 0.01:
            pa = a * min(1.0, prog * 1.6)
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            p.setPen(Qt.NoPen)
            mx, my = ctrl.mx, ctrl.my

            # 3D 圆锥内部填充粒子（让树体有体积感，不再是空壳）
            for (u, a0, kr, sizeF, color, base, ph, sp, tw) in self.fill:
                ang = a0 + rot
                r = R * u * kr
                lx = math.cos(ang) * r
                lz = math.sin(ang) * r
                xp, yp, sc, _z = proj(lx, -Ht / 2 + u * Ht, lz)
                depth = clamp((_z + R) / (2 * R), 0.0, 1.0)
                twk = 0.65 + 0.35 * math.sin(t * sp + ph)
                alpha = base * (1 - tw + tw * twk) * (1 - 0.55 * depth)
                if alpha <= 0.02:
                    continue
                sz = sizeF * (Ht / 720.0) * sc
                p.setOpacity(min(0.85, alpha * pa))
                p.fillRect(QRectF(xp - sz / 2, yp - sz / 2, sz, sz), QColor(color))

            for (u, a0, k, sizeF, color, base, ph, sp, tw, tip) in self.needles:
                ang = a0 + rot
                r = R * u * k
                lx = math.cos(ang) * r
                lz = math.sin(ang) * r
                xp, yp, sc, _z = proj(lx, -Ht / 2 + u * Ht, lz)
                x = xp + math.sin(t * 0.9 + u * Ht * 0.012 + a0 * 2) * 1.6
                y = yp
                depth = clamp((lz + R) / (2 * R), 0.0, 1.0)
                twk = 0.6 + 0.4 * math.sin(t * sp + ph)
                alpha = base * (1 - tw + tw * twk) * (1 - 0.62 * depth)
                dx = x - mx
                dy = y - my
                d2 = dx * dx + dy * dy
                if d2 < 15000:
                    alpha = min(1.0, alpha + (1 - d2 / 15000.0) * 0.55)
                if alpha <= 0.02:
                    continue
                sz = sizeF * (Ht / 720.0) * sc * (1.15 if tip else 1.0)
                p.setOpacity(alpha * pa)
                p.fillRect(QRectF(x - sz / 2, y - sz / 2, sz, sz), QColor(color))

            for (u, a0, k, color, sizeF, ph, sp, coreF) in self.lights:
                ang = a0 + rot
                r = R * u * k
                lx = math.cos(ang) * r
                lz = math.sin(ang) * r
                x, y, sc, _z = proj(lx, -Ht / 2 + u * Ht, lz)
                depth = clamp((_z + R) / (2 * R), 0.0, 1.0)
                twk = (0.5 + 0.5 * math.sin(t * sp + ph)) ** 1.4
                alpha = (0.35 + 0.65 * twk) * (1 - 0.55 * depth)
                gs = sizeF * (Ht / 720.0) * sc * (1.4 + 1.5 * twk) * 2.4
                gp = glow_pixmap(color)
                p.setOpacity(alpha * 0.9 * pa)
                p.drawPixmap(QRectF(x - gs / 2, y - gs / 2, gs, gs), gp, QRectF(gp.rect()))
                cs = coreF * (Ht / 720.0) * sc * (0.8 + 0.4 * twk)
                p.setOpacity(min(1.0, alpha * 1.15) * pa)
                p.setBrush(QColor(255, 255, 255))
                p.drawEllipse(QPointF(x, y), cs, cs)

            # 自定义文案粒子：从散开聚拢成字，像素点随呼吸轻微浮动闪烁
            self._ensure_text(W, H)
            if self.text_parts:
                ta = float(cfg.get('text_alpha', 0.85))
                kk = ease_in_out_cubic(clamp((prog - 0.22) / 0.55, 0.0, 1.0))
                if ta > 0.01 and kk > 0.01:
                    tx0 = W * float(cfg.get('text_x', 50)) / 100.0
                    ty0 = H * float(cfg['text_y']) / 100.0
                    spread = 1.0 - kk
                    psize = clamp(float(cfg.get('text_pt_size', 1.0)), 0.3, 3.0)
                    tw_amt = clamp(float(cfg.get('text_twinkle', 0.45)), 0.0, 1.0)
                    for (dx, dy, ph, sp, szf, bx, ry, ci, aop) in self.text_parts:
                        ox = math.sin(t * sp + ph) * 2.4
                        oy = math.cos(t * sp * 0.8 + ph) * 1.8
                        x = tx0 + dx + ox + (bx - 0.5) * 320.0 * spread
                        y = ty0 + dy + oy + (ry - 0.5) * 190.0 * spread
                        twk = 1.0 - tw_amt * (0.5 - 0.5 * math.sin(t * sp * 2.2 + ph * 1.7))
                        ca = ta * kk * twk * aop
                        if ca <= 0.03:
                            continue
                        p.setOpacity(min(1.0, ca))
                        sz = szf * psize
                        p.fillRect(QRectF(x - sz / 2, y - sz / 2, sz, sz), QColor(TEXT_COLORS[ci]))

            sx_p, sy_p, _scs, _zs = proj(0.0, -Ht / 2 - Ht * 0.015, 0.0)
            self._draw_star(p, sx_p, sy_p, Ht, t, pa, prog)

            if self.sparks:
                for sp_item in self.sparks:
                    sp_item[4] += dt
                self.sparks = [s for s in self.sparks if s[4] < s[5]]
                for sx, sy, vx, vy, life, maxlife, sizeF, color in self.sparks:
                    k2 = 1 - life / maxlife
                    if vx == 0 and vy == 0:
                        gs = sizeF * (Ht / 720.0) * (2.2 - k2 * 1.4) * 3.0
                        gp = glow_pixmap('#ffd166')
                        p.setOpacity(k2 * 0.8 * a)
                        p.drawPixmap(QRectF(sx - gs / 2, sy - gs / 2, gs, gs), gp, QRectF(gp.rect()))
                    else:
                        sp_item[0] += vx * dt
                        sp_item[1] += vy * dt
                        sp_item[3] += 90 * dt
                        sp_item[2] *= 0.985
                        sp_item[3] *= 0.985
                        sz = sizeF * (Ht / 720.0) * (0.5 + 0.5 * k2)
                        p.setOpacity(clamp(k2 * 1.2, 0, 1) * a)
                        p.fillRect(QRectF(sp_item[0] - sz / 2, sp_item[1] - sz / 2, sz, sz), QColor(color))

            p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        # 5. 前景雪花
        p.setPen(Qt.NoPen)
        self._draw_snow(p, self.snow_front, t, a, dt, '#e8f1ff')
        p.setOpacity(1.0)

        # 6. 桌面应用名（网格阶段）
        if cfg.get('show_labels', True) and prog < 0.55:
            gbase = self.grid_size if use_desktop else G
            font = QFont()
            font.setPixelSize(max(9, int(gbase * 0.21)))
            p.setFont(font)
            fm = QFontMetrics(font)
            maxw = int(gbase * 2.1)
            for z, x, y, size, op, pm, gl, e, name, tilt in draws:
                if e >= 0.45:
                    continue
                la = (1.0 - e * 2.2) * a
                if la <= 0.02:
                    continue
                txt = fm.elidedText(name, Qt.ElideRight, maxw)
                p.setPen(QColor(255, 255, 255, int(235 * la)))
                p.drawText(QRectF(x - maxw / 2, y + size / 2 + 2, maxw, gbase * 0.5),
                           Qt.AlignHCenter | Qt.AlignTop, txt)

        p.end()

    def _draw_star(self, p, x, y, Ht, t, pa, prog):
        pulse = 0.9 + 0.1 * math.sin(t * 2.6)
        r = Ht * 0.032 * pulse
        sa = pa * clamp((prog - 0.35) / 0.4, 0.0, 1.0)
        if sa <= 0.01:
            return
        gp = glow_pixmap('#ffd166')
        gs = r * 11
        p.setOpacity(0.85 * sa)
        p.drawPixmap(QRectF(x - gs / 2, y - gs / 2, gs, gs), gp, QRectF(gp.rect()))

        pen = QPen(QColor(255, 240, 190, 140))
        pen.setWidthF(max(1.0, Ht * 0.0022))
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for i in range(12):
            ang = i * (TAU / 12) + t * 0.15
            ln = r * (3.4 if i % 2 == 0 else 2.1) * (0.85 + 0.15 * math.sin(t * 3 + i))
            p.drawLine(QPointF(x + math.cos(ang) * r * 0.8, y + math.sin(ang) * r * 0.8),
                       QPointF(x + math.cos(ang) * ln, y + math.sin(ang) * ln))

        p.setPen(Qt.NoPen)
        p.setOpacity(1.0 * sa)
        poly = QPolygonF()
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            k = 1.0 if i % 2 == 0 else 0.45
            poly.append(QPointF(x + math.cos(ang) * r * k, y + math.sin(ang) * r * k))
        p.setBrush(QColor(255, 243, 196))
        p.drawPolygon(poly)

        p.setBrush(QColor(255, 255, 255, 240))
        p.drawEllipse(QPointF(x, y), r * 0.22, r * 0.22)


# ----------------------------------------------------------------------------
# 控制器：动画状态机 + 鼠标摇晃检测 + 托盘
# ----------------------------------------------------------------------------
class Controller(QObject):
    def __init__(self, app, lib, cfg, headless=False):
        super().__init__()
        self.app = app
        self.lib = lib
        self.cfg = cfg
        self.headless = headless

        self.all_items = []       # [(name, pm, glow)]
        self.active_items = []
        self.rebuild_items()

        self.overlay = Overlay(self)

        self.state = 'hidden'
        self.dt = 0.016
        self.mx = -9999.0
        self.my = -9999.0
        self._btn_down = False
        self.progress = 0.0
        self.scene_alpha = 0.0
        self.rot = 0.0
        self.spin = 0.0          # 拖动松手后的惯性角速度（rad/s）
        self.follow_x = 0.0      # 鼠标位置跟随的水平偏航（rad）
        self.follow_y = 0.0      # 鼠标位置跟随的俯仰（rad）
        self.time = 0.0
        self.state_t = 0.0
        self.last_t = 0.0

        # 摇晃检测
        self.shake_events = deque()
        self.shake_swing_acc = 0.0
        self.shake_dir = 0
        self.shake_last = None
        self.cooldown = 0.0
        self.hotkey_ok = False
        self._hk_filter = None
        try:
            self._hk_filter = HotkeyFilter(self)
            QApplication.instance().installNativeEventFilter(self._hk_filter)
        except Exception:
            self._hk_filter = None
        self.register_hotkey()

        self.elapsed = QElapsedTimer()
        self.elapsed.start()

        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

        self.mouse_timer = QTimer(self)
        self.mouse_timer.setInterval(16)
        self.mouse_timer.timeout.connect(self.poll_mouse)
        self.mouse_timer.start()

        self.dialog = None
        self.tray = None
        if not headless:
            self.setup_tray()
            QTimer.singleShot(500, self.prewarm)

    def prewarm(self):
        """后台预热：提前把壁纸遮罩和桌面图标取进缓存，触发时不再卡顿"""
        try:
            scr = QApplication.primaryScreen()
            if scr is None:
                return
            geo = scr.geometry()
            dpr = scr.devicePixelRatio() or 1.0
            desktop.compose_wallpaper(int(geo.width() * dpr), int(geo.height() * dpr))
            items, origin, rect = desktop.desktop_view_items()
            if items:
                winicons.com_init()
                for it in items:
                    k = it.get('key')
                    if k:
                        winicons.path_icon(k, 128, True)
        except Exception:
            pass

    def register_hotkey(self):
        try:
            user32.UnregisterHotKey(None, HOTKEY_ID)
        except Exception:
            pass
        self.hotkey_ok = False
        try:
            if not self.cfg.get('trigger_hotkey', True):
                return
            r = parse_hotkey(self.cfg.get('hotkey', ''))
            if r is None:
                return
            mods, vk = r
            ok = user32.RegisterHotKey(None, HOTKEY_ID, mods, vk)
            if not ok:
                ok = user32.RegisterHotKey(None, HOTKEY_ID, mods & ~0x4000, vk)
            self.hotkey_ok = bool(ok)
        except Exception:
            pass

    # ------------------------------------------------------------ 图标
    def rebuild_items(self):
        items = []
        for name, pm in self.lib.items:
            try:
                pm = winicons.normalize_icon(pm)
            except Exception:
                pass
            items.append((name, pm, make_glow(pm)))
        self.all_items = items
        self.apply_count()

    def apply_count(self):
        n = max(1, int(self.cfg['max_icons']))
        self.active_items = self.all_items[:n]

    def rescan_icons(self):
        self.lib.rescan()
        self.rebuild_items()
        try:
            winicons._path_icon_cache.clear()
        except Exception:
            pass
        if self.dialog is not None:
            self.dialog.refresh_info()
        if not self.headless:
            QTimer.singleShot(50, self.prewarm)

    # ------------------------------------------------------------ 配置变更
    def on_cfg_change(self, key):
        if key == 'max_icons':
            self.apply_count()
        elif key in ('hotkey', 'trigger_hotkey'):
            self.register_hotkey()
            if self.dialog is not None:
                self.dialog.refresh_info()
        elif key == 'always_on_top':
            self.overlay.apply_flags()
            if self.state != 'hidden':
                self.overlay.show()
                self.overlay._pin_layer()
        save_config(self.cfg)

    def reset_cfg(self):
        self.cfg.update(DEFAULTS)
        self.apply_count()
        save_config(self.cfg)
        if self.dialog is not None:
            self.dialog.sync_from_cfg()

    # ------------------------------------------------------------ 托盘
    def setup_tray(self):
        self.tray = QSystemTrayIcon(make_app_icon(), self.app)
        self.tray.setToolTip('XmasTree · 摇晃鼠标触发 · 单击托盘打开设置')
        menu = QMenu()
        act_toggle = menu.addAction('显示 / 隐藏圣诞树')
        act_toggle.triggered.connect(self.trigger)
        act_set = menu.addAction('参数设置…')
        act_set.triggered.connect(self.open_settings)
        act_scan = menu.addAction('重新扫描应用图标')
        act_scan.triggered.connect(self.rescan_icons)
        menu.addSeparator()
        act_quit = menu.addAction('退出')
        act_quit.triggered.connect(self.app.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray_activated)
        self.tray.show()

    def on_tray_activated(self, reason):
        # 单击（左键）托盘图标 → 打开参数设置
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open_settings()

    def open_settings(self):
        if self.dialog is None:
            self.dialog = SettingsDialog(self)
        self.dialog.sync_from_cfg()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    # ------------------------------------------------------------ 状态机
    def trigger(self):
        if self.state == 'hidden':
            self.overlay.show_overlay()
            self.state = 'morph_in'
            self.scene_alpha = 1.0
            self.progress = 0.0
            self.state_t = 0.0
        elif self.state in ('morph_in', 'tree'):
            self.state = 'morph_out'
            self.state_t = 0.0
        else:
            # 正在收回途中再次触发：重新展开
            self.overlay.show_overlay()
            self.state = 'morph_in'
            self.progress = 0.0
            self.state_t = 0.0

    def tick(self):
        now = self.elapsed.elapsed() / 1000.0
        dt = clamp(now - self.last_t, 0.0, 0.05)
        self.last_t = now
        self.time = now
        self.dt = dt
        cfg = self.cfg

        if self.state == 'morph_in':
            self.scene_alpha = 1.0
            self.state_t += dt
            dur = max(0.2, float(cfg['morph_duration']))
            u = min(1.0, self.state_t / dur)
            self.progress = ease_in_out_cubic(u)
            if u >= 1.0:
                self.progress = 1.0
                self.state = 'tree'
        elif self.state == 'tree':
            pass
        elif self.state == 'morph_out':
            self.state_t += dt
            dur = max(0.2, float(cfg['morph_duration']) * 0.8)
            u = min(1.0, self.state_t / dur)
            self.progress = 1.0 - ease_in_out_cubic(u)
            if u >= 1.0:
                self.progress = 0.0
                self.state = 'hidden'
                self.overlay.hide()
        elif self.state == 'fade_out':
            self.scene_alpha = max(0.0, self.scene_alpha - dt / 0.28)
            if self.scene_alpha <= 0.0:
                self.state = 'hidden'
                self.overlay.hide()

        # 鼠标位置跟随视角：水平偏航 + 轻微俯仰，平滑缓动
        follow_deg = float(cfg.get('mouse_follow', 26))
        follow_y_deg = float(cfg.get('mouse_follow_y', 8))
        follow_speed = clamp(float(cfg.get('mouse_follow_speed', 5.0)), 0.5, 30.0)
        ov = self.overlay
        if ((follow_deg > 0.01 or follow_y_deg > 0.01)
                and self.state in ('morph_in', 'tree') and ov is not None and ov.width() > 10):
            if self.mx < -9000:
                tgx = tgy = 0.0
            else:
                nx = clamp((self.mx - ov.width() * 0.5) / (ov.width() * 0.5), -1.0, 1.0)
                ny = clamp((self.my - ov.height() * 0.5) / (ov.height() * 0.5), -1.0, 1.0)
                tgx = -nx * math.radians(follow_deg)
                tgy = ny * math.radians(follow_y_deg)
        else:
            tgx = tgy = 0.0
        kf = min(1.0, dt * follow_speed)
        self.follow_x += (tgx - self.follow_x) * kf
        self.follow_y += (tgy - self.follow_y) * kf

        if self.state in ('morph_in', 'tree', 'morph_out'):
            self.rot += math.radians(float(cfg['rot_speed'])) * dt * min(1.0, self.progress * 1.5)
            # 拖动松手后的惯性：角速度指数衰减，转得更顺畅自然
            if self.spin != 0.0 and not getattr(self.overlay, '_press', False):
                self.rot += self.spin * dt
                self.spin *= math.exp(-dt * 2.4)
                if abs(self.spin) < 0.03:
                    self.spin = 0.0

        if self.cooldown > 0:
            self.cooldown -= dt

        if self.state != 'hidden':
            self.overlay.update()

    # ------------------------------------------------------------ 鼠标摇晃
    def poll_mouse(self):
        x, y = get_cursor()
        self.mx, self.my = x, y
        if self.shake_last is None:
            self.shake_last = (x, y)
            return
        lx, ly = self.shake_last
        dx = x - lx
        dy = y - ly
        dist = math.hypot(dx, dy)
        if dist < float(self.cfg['shake_min_dist']):
            return
        self.shake_last = (x, y)
        if not self.cfg.get('trigger_shake', True):
            self.shake_dir = 0
            self.shake_swing_acc = 0.0
            self.shake_events.clear()
            return
        axis = dx if abs(dx) >= abs(dy) else dy
        d = 1 if axis > 0 else -1
        now = time.monotonic()
        swing_min = float(self.cfg.get('shake_swing', 50))
        if self.shake_dir and d != self.shake_dir:
            # 只有这一摆的累计距离够大才算一次有效反向，避免普通移动鼠标误触发
            if self.shake_swing_acc >= swing_min:
                self.shake_events.append(now)
            self.shake_swing_acc = 0.0
        self.shake_swing_acc += dist
        self.shake_dir = d
        win = float(self.cfg['shake_window']) / 1000.0
        while self.shake_events and now - self.shake_events[0] > win:
            self.shake_events.popleft()
        need = int(self.cfg['shake_reversals'])
        if len(self.shake_events) >= need and self.cooldown <= 0:
            self.shake_events.clear()
            self.shake_swing_acc = 0.0
            self.cooldown = 1.2
            self.trigger()


# ----------------------------------------------------------------------------
# 应用图标（矢量绘制的小圣诞树）
# ----------------------------------------------------------------------------
def make_app_icon_pixmap(size=128):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = size / 128.0
    p.scale(s, s)
    # 背景圆
    g = QLinearGradient(0, 0, 0, 128)
    g.setColorAt(0, QColor('#12233f'))
    g.setColorAt(1, QColor('#060b16'))
    p.setPen(QPen(QColor(255, 255, 255, 40), 2))
    p.setBrush(QBrush(g))
    p.drawRoundedRect(4, 4, 120, 120, 28, 28)
    # 树干
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#7a4a2b'))
    p.drawRect(56, 96, 16, 18)
    # 三层树冠
    for i, (top, w, col) in enumerate([(18, 30, '#2fbf85'), (40, 42, '#26a874'), (66, 54, '#1d8f60')]):
        p.setBrush(QColor(col))
        p.drawPolygon(QPolygonF([QPointF(64, top), QPointF(64 + w, top + 38), QPointF(64 - w, top + 38)]))
    # 星星
    p.setBrush(QColor('#ffd95e'))
    p.drawPolygon(QPolygonF([QPointF(64, 4), QPointF(69, 15), QPointF(81, 16), QPointF(72, 24),
                             QPointF(75, 36), QPointF(64, 30), QPointF(53, 36), QPointF(56, 24),
                             QPointF(47, 16), QPointF(59, 15)]))
    p.end()
    return pm


def _resource_path(name):
    base = getattr(sys, '_MEIPASS', None)
    if base:
        fp = os.path.join(base, name)
        if os.path.isfile(fp):
            return fp
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def make_app_icon():
    ico = _resource_path('app.ico')
    if os.path.isfile(ico):
        ic = QIcon(ico)
        if not ic.isNull():
            return ic
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128):
        ic.addPixmap(make_app_icon_pixmap(s))
    return ic


def rounded_pixmap(pm, size, radius):
    """把 pixmap 居中裁成正方形并做成圆角（统一按物理像素合成，兼容高 DPI 屏）"""
    if pm is None or pm.isNull():
        return pm
    # 先转成普通 QImage，丢掉来源 pixmap 自带的 devicePixelRatio，
    # 避免在 125% / 150% 缩放屏上因 DPR 不一致导致头像缩小并偏移
    img = pm.toImage()
    img.setDevicePixelRatio(1.0)
    w, h = img.width(), img.height()
    if w < 2 or h < 2:
        return pm
    side = min(w, h)
    img = img.copy((w - side) // 2, (h - side) // 2, side, side)

    dpr = 1.0
    try:
        scr = QApplication.primaryScreen()
        if scr is not None:
            dpr = max(1.0, float(scr.devicePixelRatio() or 1.0))
    except Exception:
        dpr = 1.0
    px = max(2, int(round(size * dpr)))
    img = img.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    img.setDevicePixelRatio(1.0)

    out = QPixmap(px, px)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, px, px, radius * dpr, radius * dpr)
    p.setClipPath(path)
    p.drawImage(0, 0, img)
    p.end()
    out.setDevicePixelRatio(dpr)
    return out


# ----------------------------------------------------------------------------
# 参数面板（Material 3 Expressive 风格控件）
# ----------------------------------------------------------------------------
M3 = {
    'bg': '#0E0E0E',
    'card': '#1C1C1C',
    'field': '#0E0E0E',
    'primary': '#EDEDED',
    'onPrimary': '#121212',
    'secondary': '#2C2C2C',
    'onSecondary': '#EDEDED',
    'onSurface': '#F2F2F2',
    'onSurfaceVar': '#A6A6A6',
    'outline': '#8C8C8C',
    'outlineVar': '#3C3C3C',
    'track': '#3C3C3C',
}

DIALOG_QSS = """
QDialog { background: %(bg)s; }
QLabel { color: %(onSurface)s; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { width: 6px; background: transparent; margin: 6px 0; }
QScrollBar::handle:vertical { background: %(outlineVar)s; border-radius: 3px; min-height: 36px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { background: #2B2930; color: #E6E0E9; border: 1px solid %(outlineVar)s; padding: 4px 8px; }
""" % M3


class M3Slider(QWidget):
    """Material 3 Expressive 滑块：标题 + 数值 + 圆角轨道 + 可伸缩手柄"""
    changed = Signal(int)

    def __init__(self, key, title, mn, mx, step, fmt, cfg, on_change):
        super().__init__()
        self.key = key
        self.title = title
        self.mn = float(mn)
        self.mx = float(mx)
        self.step = float(step)
        self.fmt = fmt
        self.cfg = cfg
        self.on_change = on_change
        self.steps = max(1, int(round((self.mx - self.mn) / self.step)))
        self.idx = 0
        self.hover = False
        self.press = False
        self.setMouseTracking(True)
        self.setFixedHeight(64)
        self.setCursor(Qt.PointingHandCursor)
        self.set_value(cfg.get(key, mn))

    def val_from_idx(self, i):
        v = self.mn + i * self.step
        return int(round(v)) if self.step >= 1 else round(v, 3)

    def set_value(self, v):
        try:
            i = int(round((float(v) - self.mn) / self.step))
        except Exception:
            i = 0
        self.idx = int(clamp(i, 0, self.steps))
        self.update()

    def _set_from_x(self, x):
        pad = 10.0
        w = max(1.0, self.width() - pad * 2)
        t = clamp((x - pad) / w, 0.0, 1.0)
        i = int(round(t * self.steps))
        if i != self.idx:
            self.idx = i
            v = self.val_from_idx(i)
            self.cfg[self.key] = v
            self.on_change(self.key)
            self.update()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.press = True
            self._set_from_x(ev.position().x())
            self.update()

    def mouseMoveEvent(self, ev):
        if self.press:
            self._set_from_x(ev.position().x())

    def mouseReleaseEvent(self, ev):
        self.press = False
        self.update()

    def enterEvent(self, ev):
        self.hover = True
        self.update()

    def leaveEvent(self, ev):
        self.hover = False
        self.update()

    def wheelEvent(self, ev):
        # 滚轮不调节参数：忽略事件，让外层滚动区域照常滚动
        ev.ignore()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = self.width()
        f = QFont()
        f.setPixelSize(14)
        f.setWeight(QFont.Medium)
        p.setFont(f)
        p.setPen(QColor(M3['onSurface']))
        p.drawText(QRectF(2, 4, w - 96, 20), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        val = self.val_from_idx(self.idx)
        try:
            txt = self.fmt.format(val)
        except Exception:
            txt = str(val)
        p.setPen(QColor(M3['primary']))
        p.drawText(QRectF(w - 96, 4, 94, 20), Qt.AlignRight | Qt.AlignVCenter, txt)

        pad = 10.0
        ty = 36.0
        th = 16.0
        ra = th / 2.0
        t = (self.idx / self.steps) if self.steps else 0.0
        x0, x1 = pad, w - pad
        cy = ty + th / 2.0

        # 轨道底
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(M3['track']))
        p.drawRoundedRect(QRectF(x0, ty, x1 - x0, th), ra, ra)

        # 已填充段：裁剪在轨道内填充，左端保持圆头、右端平齐贴住手柄
        kx = x0 + (x1 - x0) * t
        if kx - x0 > 0.5:
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(x0, ty, x1 - x0, th), ra, ra)
            p.setClipPath(clip)
            p.fillRect(QRectF(x0, ty, kx - x0, th), QColor(M3['primary']))
            p.restore()

        # 手柄：独立胶囊，用卡片底色描一圈间隔环，避免和已填充段糊成一块
        active = self.hover or self.press
        hw = 8.0 if active else 6.0
        hh = 30.0 if active else 24.0
        gap = 4.5
        p.setBrush(QColor(M3['primary']))
        p.setPen(QPen(QColor(M3['card']), gap))
        p.drawRoundedRect(QRectF(kx - hw / 2.0, cy - hh / 2.0, hw, hh), hw / 2.0, hw / 2.0)
        p.end()


class M3Switch(QWidget):
    """Material 3 Expressive 开关"""
    changed = Signal(bool)

    def __init__(self, key, title, cfg, on_change):
        super().__init__()
        self.key = key
        self.title = title
        self.cfg = cfg
        self.on_change = on_change
        self.checked = bool(cfg.get(key, False))
        self.anim = 1.0 if self.checked else 0.0
        self.setFixedHeight(46)
        self.setCursor(Qt.PointingHandCursor)

    def set_value(self, v):
        self.checked = bool(v)
        self.anim = 1.0 if self.checked else 0.0
        self.update()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.toggle()

    def toggle(self):
        self.checked = not self.checked
        self.cfg[self.key] = self.checked
        self.on_change(self.key)
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = self.width()
        f = QFont()
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(QColor(M3['onSurface']))
        p.drawText(QRectF(2, 0, w - 70, self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.title)

        tw, th = 52.0, 32.0
        tx = w - tw - 2.0
        ty = (self.height() - th) / 2.0
        r = th / 2.0
        p.setPen(Qt.NoPen)
        if self.checked:
            p.setBrush(QColor(M3['primary']))
            p.drawRoundedRect(QRectF(tx, ty, tw, th), r, r)
            ds = 24.0
            p.setBrush(QColor(M3['onPrimary']))
            p.drawEllipse(QPointF(tx + tw - r, ty + r), ds / 2.0 + 2.0, ds / 2.0 + 2.0)
        else:
            p.setBrush(QColor('#333333'))
            p.drawRoundedRect(QRectF(tx, ty, tw, th), r, r)
            p.setBrush(QColor('#CFCFCF'))
            p.drawEllipse(QPointF(tx + r, ty + r), 11.0, 11.0)
            p.setPen(QPen(QColor(M3['outline']), 2.0))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(tx, ty, tw, th), r, r)
        p.end()


HK_QT_SPECIAL = {
    Qt.Key_Space: 'Space', Qt.Key_Return: 'Enter', Qt.Key_Enter: 'Enter',
    Qt.Key_Tab: 'Tab', Qt.Key_Backspace: 'Backspace', Qt.Key_Delete: 'Delete',
    Qt.Key_Insert: 'Insert', Qt.Key_Home: 'Home', Qt.Key_End: 'End',
    Qt.Key_PageUp: 'PageUp', Qt.Key_PageDown: 'PageDown',
    Qt.Key_Up: 'Up', Qt.Key_Down: 'Down', Qt.Key_Left: 'Left', Qt.Key_Right: 'Right',
    Qt.Key_QuoteLeft: '`', Qt.Key_Minus: '-', Qt.Key_Equal: '=',
    Qt.Key_BracketLeft: '[', Qt.Key_BracketRight: ']', Qt.Key_Backslash: '\\',
    Qt.Key_Semicolon: ';', Qt.Key_Apostrophe: "'", Qt.Key_Comma: ',',
    Qt.Key_Period: '.', Qt.Key_Slash: '/',
}


def hk_qt_key_name(k):
    """Qt 按键码 -> 与 parse_hotkey 兼容的键名；不支持返回 None"""
    if 0x41 <= k <= 0x5A:
        return chr(k)
    if 0x30 <= k <= 0x39:
        return chr(k)
    if Qt.Key_F1 <= k <= Qt.Key_F24:
        return 'F%d' % (k - Qt.Key_F1 + 1)
    return HK_QT_SPECIAL.get(k)


def hk_mods_names(mods):
    names = []
    if mods & Qt.ControlModifier:
        names.append('Ctrl')
    if mods & Qt.AltModifier:
        names.append('Alt')
    if mods & Qt.ShiftModifier:
        names.append('Shift')
    if mods & Qt.MetaModifier:
        names.append('Win')
    return names


class M3HotkeyField(QWidget):
    """Material 3 风格快捷键选择器：点击后直接按下键盘组合键自动记录"""

    def __init__(self, key, title, cfg, on_change):
        super().__init__()
        self.key = key
        self.title = title
        self.cfg = cfg
        self.on_change = on_change
        self.value = str(cfg.get(key, '') or '')
        self.capturing = False
        self.preview = ''
        self.hint = ''
        self.hover = False
        self.focus_in = False
        self.setFixedHeight(84)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def set_value(self, v):
        self.value = str(v or '')
        self.capturing = False
        self.preview = ''
        self.hint = ''
        self.update()

    # ---- 开始 / 结束采集 ----
    def start_capture(self):
        self.capturing = True
        self.preview = ''
        self.hint = ''
        self.setFocus(Qt.MouseFocusReason)
        try:
            self.grabKeyboard()
        except Exception:
            pass
        self.update()

    def stop_capture(self):
        if self.capturing:
            self.capturing = False
            self.preview = ''
            try:
                self.releaseKeyboard()
            except Exception:
                pass
            self.update()

    def _flash(self, msg):
        self.hint = msg
        self.update()
        QTimer.singleShot(1500, self._clear_hint)

    def _clear_hint(self):
        if self.hint:
            self.hint = ''
            self.update()

    # ---- 交互 ----
    def _field_rect(self):
        return QRectF(0, 32, self.width(), 44)

    def _clear_rect(self):
        r = self._field_rect()
        return QRectF(r.right() - 36, r.top() + 9, 26, 26)

    def _in_clear(self, pos):
        return (not self.capturing) and bool(self.value) and self._clear_rect().contains(pos)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.position()
        if self._in_clear(pos):
            self.value = ''
            self.cfg[self.key] = ''
            self.on_change(self.key)
            self.update()
            return
        if self.capturing:
            return
        self.start_capture()

    def enterEvent(self, ev):
        self.hover = True
        self.update()

    def leaveEvent(self, ev):
        self.hover = False
        self.update()

    def focusInEvent(self, ev):
        self.focus_in = True
        self.update()

    def focusOutEvent(self, ev):
        self.focus_in = False
        self.stop_capture()
        self.update()

    def keyPressEvent(self, ev):
        if not self.capturing:
            super().keyPressEvent(ev)
            return
        k = ev.key()
        if k in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta):
            # 还在按修饰键：实时预览
            names = hk_mods_names(ev.modifiers())
            self.preview = '+'.join(names)
            self.update()
            ev.accept()
            return
        if k == Qt.Key_Escape:
            self.stop_capture()
            ev.accept()
            return
        name = hk_qt_key_name(k)
        if not name:
            self._flash('不支持的按键，请换一个')
            ev.accept()
            return
        mods = ev.modifiers()
        parts = hk_mods_names(mods) + [name]
        txt = '+'.join(parts)
        self.value = txt
        self.cfg[self.key] = txt
        self.on_change(self.key)
        self.stop_capture()
        self.update()
        ev.accept()

    def keyReleaseEvent(self, ev):
        if self.capturing:
            ev.accept()
            return
        super().keyReleaseEvent(ev)

    def mouseReleaseEvent(self, ev):
        ev.accept()

    # ---- 绘制 ----
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = self.width()

        f = QFont()
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor(M3['onSurfaceVar']))
        p.drawText(QRectF(2, 2, w - 4, 24), Qt.AlignLeft | Qt.AlignVCenter, self.title)

        r = self._field_rect()
        rr = 14.0
        active = self.capturing or self.focus_in
        p.setPen(QPen(QColor(M3['primary'] if active else M3['outlineVar']), 2.0 if active else 1.0))
        p.setBrush(QColor(M3['field']))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rr, rr)

        cy = r.top() + r.height() / 2.0
        if self.capturing:
            if self.hint:
                p.setPen(QColor('#FF8A8A'))
                f2 = QFont(); f2.setPixelSize(13); p.setFont(f2)
                p.drawText(QRectF(r.left() + 14, r.top(), r.width() - 28, r.height()),
                           Qt.AlignLeft | Qt.AlignVCenter, self.hint)
            else:
                txt = (self.preview + '+…') if self.preview else '请按下快捷键…（Esc 取消）'
                p.setPen(QColor(M3['onSurfaceVar']))
                f2 = QFont(); f2.setPixelSize(13); p.setFont(f2)
                p.drawText(QRectF(r.left() + 14, r.top(), r.width() - 28, r.height()),
                           Qt.AlignLeft | Qt.AlignVCenter, txt)
        elif self.value:
            # 键帽
            tokens = self.value.split('+')
            x = r.left() + 12
            kf = QFont(); kf.setPixelSize(12); kf.setWeight(QFont.DemiBold); p.setFont(kf)
            fm = QFontMetrics(kf)
            for i, tk in enumerate(tokens):
                tw = fm.horizontalAdvance(tk) + 18
                th = 26.0
                kr = QRectF(x, cy - th / 2.0, tw, th)
                p.setPen(QPen(QColor(M3['outline']), 1.0))
                p.setBrush(QColor('#262626'))
                p.drawRoundedRect(kr, 8, 8)
                p.setPen(QColor(M3['onSurface']))
                p.drawText(kr, Qt.AlignCenter, tk)
                x += tw
                if i < len(tokens) - 1:
                    p.setPen(QColor(M3['onSurfaceVar']))
                    p.drawText(QRectF(x, cy - 12, 16, 24), Qt.AlignCenter, '+')
                    x += 16
            # 清除按钮
            cr = self._clear_rect()
            p.setPen(QPen(QColor(M3['outline']), 1.0))
            p.setBrush(QColor('#262626') if not self.hover else QColor('#333333'))
            p.drawEllipse(cr)
            p.setPen(QPen(QColor(M3['onSurface']), 1.4))
            p.drawLine(QPointF(cr.center().x() - 4.5, cr.center().y() - 4.5),
                       QPointF(cr.center().x() + 4.5, cr.center().y() + 4.5))
            p.drawLine(QPointF(cr.center().x() + 4.5, cr.center().y() - 4.5),
                       QPointF(cr.center().x() - 4.5, cr.center().y() + 4.5))
        else:
            p.setPen(QColor('#6E6E6E'))
            f2 = QFont(); f2.setPixelSize(13); p.setFont(f2)
            p.drawText(QRectF(r.left() + 14, r.top(), r.width() - 28, r.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, '点击后按下键盘自动选择（留空不启用）')
        p.end()


class M3TextField(QWidget):
    """Material 3 风格文本输入框"""

    def __init__(self, key, title, cfg, on_change):
        super().__init__()
        self.key = key
        self.cfg = cfg
        self.on_change = on_change
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 8)
        lay.setSpacing(6)
        lb = QLabel(title)
        lb.setStyleSheet('color:%s; font-size:13px;' % M3['onSurfaceVar'])
        lay.addWidget(lb)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText('输入要显示的文字，例如：Merry Christmas')
        self.edit.setStyleSheet(
            'QLineEdit{background:%s; border:1px solid %s; border-radius:14px; padding:11px 14px;'
            ' color:%s; font-size:14px; selection-background-color:%s; selection-color:%s;}'
            'QLineEdit:focus{border:2px solid %s; padding:10px 13px;}'
            % (M3['field'], M3['outlineVar'], M3['onSurface'], M3['primary'], M3['onPrimary'], M3['primary'])
        )
        self.edit.blockSignals(True)
        self.edit.setText(str(cfg.get(key, '')))
        self.edit.blockSignals(False)
        self.edit.textChanged.connect(self._on_text)
        lay.addWidget(self.edit)

    def _on_text(self, s):
        self.cfg[self.key] = s
        self.on_change(self.key)

    def set_value(self, v):
        self.edit.blockSignals(True)
        self.edit.setText(str(v))
        self.edit.blockSignals(False)


class M3Button(QPushButton):
    """Material 3 Expressive 胶囊按钮：filled / tonal / outlined"""

    def __init__(self, text, kind='filled'):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40)
        self.setMinimumWidth(96)
        pad = 'padding: 0 20px;'
        if kind == 'filled':
            qss = ('QPushButton{background:%s; color:%s; border:none; border-radius:20px; %s font-size:14px; font-weight:600;}'
                   'QPushButton:hover{background:#FFFFFF;} QPushButton:pressed{background:#D4D4D4;}'
                   % (M3['primary'], M3['onPrimary'], pad))
        elif kind == 'tonal':
            qss = ('QPushButton{background:%s; color:%s; border:none; border-radius:20px; %s font-size:14px; font-weight:600;}'
                   'QPushButton:hover{background:#3A3A3A;} QPushButton:pressed{background:#474747;}'
                   % (M3['secondary'], M3['onSecondary'], pad))
        else:
            qss = ('QPushButton{background:transparent; color:%s; border:1px solid %s; border-radius:20px; %s font-size:14px; font-weight:600;}'
                   'QPushButton:hover{background:#1F1F1F;} QPushButton:pressed{background:#2A2A2A;}'
                   % (M3['primary'], M3['outline'], pad))
        self.setStyleSheet(qss)


def _draw_line_icon(p, kind, cx, cy, r):
    """自绘黑白线性小图标：user / group / music"""
    pen = QPen(QColor(M3['onSurface']))
    pen.setWidthF(1.7)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if kind == 'user':
        p.drawEllipse(QPointF(cx, cy - r * 0.30), r * 0.30, r * 0.30)
        p.drawArc(QRectF(cx - r * 0.62, cy + r * 0.02, r * 1.24, r * 1.24), 0 * 16, 180 * 16)
    elif kind == 'group':
        p.drawEllipse(QPointF(cx - r * 0.22, cy - r * 0.28), r * 0.26, r * 0.26)
        p.drawArc(QRectF(cx - r * 0.78, cy + r * 0.00, r * 1.12, r * 1.12), 0 * 16, 180 * 16)
        p.drawEllipse(QPointF(cx + r * 0.36, cy - r * 0.14), r * 0.22, r * 0.22)
        p.drawArc(QRectF(cx + r * 0.02, cy + r * 0.12, r * 0.92, r * 0.92), 0 * 16, 165 * 16)
    elif kind == 'music':
        p.drawEllipse(QPointF(cx - r * 0.36, cy + r * 0.42), r * 0.27, r * 0.21)
        p.drawLine(QPointF(cx - r * 0.11, cy + r * 0.40), QPointF(cx - r * 0.11, cy - r * 0.55))
        p.drawLine(QPointF(cx - r * 0.11, cy - r * 0.55), QPointF(cx + r * 0.42, cy - r * 0.38))
        p.drawLine(QPointF(cx + r * 0.42, cy - r * 0.38), QPointF(cx + r * 0.42, cy + r * 0.22))


QQ_GROUP_URL = ('https://qun.qq.com/universal-share/share?ac=1&authKey='
                '96PvInRbpXtr5UA0Vr%2B8b7l9%2B1nGpFCUrOUp3kocn%2FdJth4UFFXVv3NmV5zQPIL%2B'
                '&busi_data=eyJncm91cENvZGUiOiI1MjY0MTU5NTQiLCJ0b2tlbiI6Im1LaU1ua2duK2M3NG15MFY5'
                'andxMTkybzE3elMvQVRldkVYdFVGM2kyUHNZQnhjRUNHQ1BDKzlUbElSbWJyUlMiLCJ1aW4iOiIxNzQ1'
                'MzAwOTc4In0%3D'
                '&data=ujkbpBJDBlwuPs4fTRAXOLDeTWEWHJEboPAQsaHCymFtqbhj2lYQ_x3YpzxB46bFlBPrR7XpeRPSuLfeH-8sAg'
                '&svctype=4&tempid=h5_group_info')
DOUYIN_URL = 'https://v.douyin.com/7IfRQAa4kos/'
REPO_URL = 'https://github.com/lubenjian88/XmasTree'


class DevCard(QWidget):
    """顶部开发者卡片 · Material 3 Expressive：大圆角 tonal 卡片 + 头像 + 点击跳转链接的信息磁贴"""

    INFO = [
        ('group', '交流群', '2169080415', QQ_GROUP_URL),
        ('music', '抖音', 'lubenjian88', DOUYIN_URL),
    ]

    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self.hover_i = -1
        self.hover_repo = False
        self.avatar = None
        pm = make_app_icon().pixmap(128, 128)
        if not pm.isNull():
            self.avatar = rounded_pixmap(pm, 64, 20)
        self.setFixedHeight(152)
        self.setMouseTracking(True)
        self.setCursor(Qt.ArrowCursor)

    # ---- 几何 ----
    def _tiles(self):
        w = self.width()
        pad = 18
        gap = 8
        n = len(self.INFO)
        tw = (w - pad * 2 - gap * (n - 1)) / n
        return [QRectF(pad + i * (tw + gap), 92, tw, 46) for i in range(n)]

    def _repo_rect(self):
        return QRectF(self.width() - 18 - 96, 20, 96, 30)

    # ---- 交互 ----
    def mouseMoveEvent(self, ev):
        pos = ev.position()
        hit_repo = self._repo_rect().contains(pos)
        hit = -1
        if not hit_repo:
            for i, r in enumerate(self._tiles()):
                if r.contains(pos):
                    hit = i
                    break
        if hit != self.hover_i or hit_repo != self.hover_repo:
            self.hover_i = hit
            self.hover_repo = hit_repo
            self.setCursor(Qt.PointingHandCursor if (hit >= 0 or hit_repo) else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, ev):
        if self.hover_i != -1 or self.hover_repo:
            self.hover_i = -1
            self.hover_repo = False
            self.setCursor(Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.position()
        if self._repo_rect().contains(pos):
            try:
                QDesktopServices.openUrl(QUrl(REPO_URL))
            except Exception:
                pass
            return
        tiles = self._tiles()
        for i, r in enumerate(tiles):
            if r.contains(pos):
                url = self.INFO[i][3]
                try:
                    QDesktopServices.openUrl(QUrl(url))
                except Exception:
                    pass
                return

    # ---- 绘制 ----
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()

        # 卡片底：大圆角 + 纵向渐变 + 细描边
        card = QRectF(0.5, 0.5, w - 1, h - 1)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, QColor('#242424'))
        g.setColorAt(0.55, QColor('#1E1E1E'))
        g.setColorAt(1.0, QColor('#191919'))
        p.setPen(QPen(QColor('#2E2E2E'), 1.0))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(card, 28, 28)

        # 左上角光晕（Expressive 的 tonal 强调）
        rg = QRadialGradient(46, 24, 180)
        rg.setColorAt(0.0, QColor(255, 255, 255, 20))
        rg.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(rg))
        p.drawRoundedRect(card.adjusted(1, 1, -1, -1), 27, 27)

        # 头像：圆角 squircle + 描边 + 投影
        ax, ay, asz = 20.0, 20.0, 64.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 80))
        p.drawRoundedRect(QRectF(ax, ay + 3, asz, asz), 20, 20)
        if self.avatar is not None:
            p.drawPixmap(int(ax), int(ay), self.avatar)
        p.setPen(QPen(QColor('#3D3D3D'), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(ax, ay, asz, asz), 20, 20)

        # 名称区
        tx = ax + asz + 16.0
        f = QFont()
        f.setPixelSize(11)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.6)
        p.setFont(f)
        p.setPen(QColor(M3['onSurfaceVar']))
        p.drawText(QRectF(tx, ay + 2, w - tx - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, 'DEVELOPER · 开发者')

        f2 = QFont()
        f2.setPixelSize(26)
        f2.setWeight(QFont.DemiBold)
        p.setFont(f2)
        p.setPen(QColor(M3['onSurface']))
        p.drawText(QRectF(tx, ay + 18, w - tx - 16, 34), Qt.AlignLeft | Qt.AlignVCenter, '7513')

        # 右上角仓库跳转按钮
        rr_ = self._repo_rect()
        p.setPen(QPen(QColor('#4A4A4A') if self.hover_repo else QColor('#3A3A3A'), 1.0))
        p.setBrush(QColor('#383838') if self.hover_repo else QColor('#282828'))
        p.drawRoundedRect(rr_, 15, 15)
        rf = QFont()
        rf.setPixelSize(11)
        rf.setWeight(QFont.DemiBold)
        p.setFont(rf)
        p.setPen(QColor(M3['onSurface'] if self.hover_repo else M3['onSurfaceVar']))
        p.drawText(rr_, Qt.AlignCenter, 'GitHub ↗')

        # 信息磁贴：可点击复制
        for i, (kind, label, value, _url) in enumerate(self.INFO):
            r = self._tiles()[i]
            hov = (self.hover_i == i)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#333333') if hov else QColor('#262626'))
            p.drawRoundedRect(r, 16, 16)
            if hov:
                p.setPen(QPen(QColor('#4A4A4A'), 1.0))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)

            # 图标圆底
            icx = r.left() + 23.0
            icy = r.center().y()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#3A3A3A') if hov else QColor('#303030'))
            p.drawEllipse(QPointF(icx, icy), 14.0, 14.0)
            _draw_line_icon(p, kind, icx, icy, 10.0)

            # 文本
            tf = QFont()
            tf.setPixelSize(10)
            p.setFont(tf)
            p.setPen(QColor(M3['onSurfaceVar']))
            p.drawText(QRectF(r.left() + 43, r.top() + 7, r.width() - 49, 14),
                       Qt.AlignLeft | Qt.AlignVCenter, label)
            vf = QFont()
            vf.setPixelSize(13)
            vf.setWeight(QFont.DemiBold)
            p.setFont(vf)
            p.setPen(QColor(M3['onSurface']))
            p.drawText(QRectF(r.left() + 43, r.top() + 21, r.width() - 49, 18),
                       Qt.AlignLeft | Qt.AlignVCenter, value)
        p.end()


class SettingsDialog(QDialog):
    def __init__(self, ctrl):
        super().__init__(None)
        self.ctrl = ctrl
        self.setWindowTitle('XmasTree · Settings')
        self.setWindowIcon(make_app_icon())
        self.resize(560, 800)
        self.setMinimumSize(500, 620)
        self.setStyleSheet(DIALOG_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(8)

        title = QLabel('XmasTree')
        title.setStyleSheet('color:%s; font-size:26px; font-weight:600;' % M3['onSurface'])
        root.addWidget(title)
        root.addWidget(self._build_dev_card())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;}')
        body = QWidget()
        body.setStyleSheet('background:transparent;')
        vbox = QVBoxLayout(body)
        vbox.setContentsMargins(0, 6, 8, 6)
        vbox.setSpacing(12)

        self.rows = []
        for gname, params in PARAM_GROUPS:
            card = QFrame()
            card.setObjectName('card')
            card.setStyleSheet('#card{background:%s; border-radius:24px;}' % M3['card'])
            lay = QVBoxLayout(card)
            lay.setContentsMargins(18, 14, 18, 12)
            lay.setSpacing(2)
            gl = QLabel(gname)
            gl.setStyleSheet('color:%s; font-size:12px; font-weight:600; letter-spacing:1px;' % M3['primary'])
            lay.addWidget(gl)
            for key, ttl, mn, mx, step, fmt in params:
                if mn == 'bool':
                    row = M3Switch(key, ttl, ctrl.cfg, ctrl.on_cfg_change)
                elif mn == 'hotkey':
                    row = M3HotkeyField(key, ttl, ctrl.cfg, ctrl.on_cfg_change)
                elif mn == 'str':
                    row = M3TextField(key, ttl, ctrl.cfg, ctrl.on_cfg_change)
                else:
                    row = M3Slider(key, ttl, mn, mx, step, fmt, ctrl.cfg, ctrl.on_cfg_change)
                lay.addWidget(row)
                self.rows.append(row)
            vbox.addWidget(card)
        vbox.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        b_try = M3Button('触发一次', 'filled')
        b_try.clicked.connect(ctrl.trigger)
        b_reset = M3Button('恢复默认', 'outlined')
        b_reset.clicked.connect(ctrl.reset_cfg)
        btns.addWidget(b_try)
        btns.addWidget(b_reset)
        btns.addStretch(1)
        root.addLayout(btns)

        self.refresh_info()

    def _build_dev_card(self):
        return DevCard(self)

    def refresh_info(self):
        if not hasattr(self, 'info'):
            return
        n_all = len(self.ctrl.all_items)
        n_use = len(self.ctrl.active_items)
        src = '缓存' if self.ctrl.lib.source == 'cache' else '扫描'
        hk = ''
        if self.ctrl.cfg.get('trigger_hotkey', True):
            name = str(self.ctrl.cfg.get('hotkey', '')).strip()
            if name:
                hk = ' · 快捷键 %s %s' % (name, '已生效' if self.ctrl.hotkey_ok else '未生效')
        elif str(self.ctrl.cfg.get('hotkey', '')).strip() == '':
            hk = ' · 快捷键未设置'
        else:
            hk = ' · 快捷键已关闭'
        self.info.setText('图标 %d/%d（%s）%s' % (n_use, n_all, src, hk))

    def sync_from_cfg(self):
        for row in self.rows:
            row.set_value(self.ctrl.cfg.get(row.key, ''))
        self.refresh_info()


def run_render(out_path, progress, cfg):
    """--render out.png --progress 1.0 ：离屏渲染一帧，便于检查效果"""
    app = QApplication.instance() or QApplication(sys.argv)
    lib = IconLibrary()
    lib.load()
    ctrl = Controller(app, lib, cfg, headless=True)
    ctrl.overlay.resize(1920, 1080)
    ctrl.overlay._load_desktop_scene(ctrl.overlay.geometry(), 1.0)
    ctrl.scene_alpha = 1.0
    ctrl.progress = float(progress)
    ctrl.rot = 0.0
    ctrl.state = 'tree' if progress >= 0.99 else 'morph_in'
    ctrl.time = 3.0
    pm = QPixmap(1920, 1080)
    pm.fill(QColor('#04070f'))
    ctrl.overlay.render(pm)
    pm.save(out_path)
    print('rendered', out_path, 'icons=', len(ctrl.active_items))


def main():
    args = sys.argv[1:]
    cfg = load_config()

    if '--render' in args:
        out = args[args.index('--render') + 1] if len(args) > args.index('--render') + 1 else 'preview.png'
        prog = 1.0
        if '--progress' in args:
            prog = float(args[args.index('--progress') + 1])
        run_render(out, prog, cfg)
        return

    app = QApplication(sys.argv)
    app.setApplicationName('XmasTree')
    app.setApplicationDisplayName('XmasTree')
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_app_icon())

    lib = IconLibrary()
    lib.load()

    ctrl = Controller(app, lib, cfg)

    # 启动后默认先打开参数设置窗口（单击托盘仍可再次打开）
    if '--no-settings' not in args and '--render' not in args:
        QTimer.singleShot(0, ctrl.open_settings)

    if '--show' in args:
        ctrl.trigger()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
