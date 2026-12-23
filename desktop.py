# -*- coding: utf-8 -*-
"""
真实桌面图标读取 + 壁纸遮罩合成
  - 用 Shell COM：IShellWindows -> IShellServiceProvider -> IShellBrowser -> IShellView -> IFolderView
    读取桌面每个图标的名称、解析键、相对网格位置，再换算成屏幕像素坐标
  - 图标图片仍由 winicons 提供（IShellItemImageFactory，256px）
  - 壁纸遮罩：读注册表壁纸路径与铺法，自己铺一张与主屏同尺寸的图，用来盖住真实图标
"""
import os
import ctypes
import struct
import uuid
import winreg
from ctypes import wintypes

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QBrush

import winicons

ole32 = ctypes.windll.ole32
shell32 = ctypes.windll.shell32
user32 = ctypes.windll.user32

CLSID_ShellWindows = '9BA05972-F6A8-11CF-A442-00A0C90A8F39'
IID_IShellWindows = '85CB6900-4D95-11CF-960C-0080C7F4EE85'
IID_IServiceProvider = '6D5140C1-7436-11CE-8034-00AA006009FA'
SID_STopLevelBrowser = '4C96BE40-915C-11CF-99D3-00AA004AE837'
IID_IShellBrowser = '000214E2-0000-0000-C000-000000000046'
IID_IFolderView = 'cde725b0-ccc9-4519-917e-325d72fab4ce'

SWC_DESKTOP = 8
SWFO_NEEDDISPATCH = 1
SVGIO_ALLVIEW = 2
SIGDN_NORMALDISPLAY = 0
SIGDN_DESKTOPABSOLUTEPARSING = 0x80028000

CLSCTX_ALL = 23

ole32.CoCreateInstance.argtypes = [ctypes.POINTER(winicons.GUID), ctypes.c_void_p, wintypes.DWORD,
                                   ctypes.POINTER(winicons.GUID), ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.c_long
shell32.SHGetNameFromIDList.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_wchar_p)]
shell32.SHGetNameFromIDList.restype = ctypes.c_long
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL


class _POINT(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


def _fn(ptr, index, restype, *argtypes):
    vt = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vt[index])


def _release(ptr):
    if ptr:
        try:
            _fn(ptr, 2, ctypes.c_ulong)(ptr)
        except Exception:
            pass


def com_init():
    try:
        ole32.CoInitializeEx(None, 0x2)
    except Exception:
        pass


def _name_from_pidl(pidl, sigdn):
    p = ctypes.c_wchar_p()
    try:
        if shell32.SHGetNameFromIDList(pidl, sigdn, ctypes.byref(p)) != 0 or not p.value:
            return ''
        return p.value
    except Exception:
        return ''
    finally:
        try:
            if p.value:
                ole32.CoTaskMemFree(p)
        except Exception:
            pass


# ----------------------------------------------------------------------------
# 桌面视图：位置 / 名称
# ----------------------------------------------------------------------------
def desktop_view_items():
    """
    返回 (items, origin, list_rect)
      items: [{'name','key','x','y'}]，x/y 为相对桌面列表窗口左上角的像素坐标
      origin: (left, top) 列表窗口在屏幕上的物理像素位置
      list_rect: (left, top, right, bottom) 或 None
    失败返回 (None, (0, 0), None)
    """
    com_init()
    sw = ctypes.c_void_p()
    disp = ctypes.c_void_p()
    sp = ctypes.c_void_p()
    browser = ctypes.c_void_p()
    view = ctypes.c_void_p()
    fv = ctypes.c_void_p()
    try:
        clsid = winicons._guid(CLSID_ShellWindows)
        iid = winicons._guid(IID_IShellWindows)
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, CLSCTX_ALL, ctypes.byref(iid), ctypes.byref(sw))
        if hr != 0 or not sw.value:
            return None, (0, 0), None

        loc = ctypes.create_string_buffer(32)
        root = ctypes.create_string_buffer(32)
        struct.pack_into('<H', loc, 0, 3)      # VT_I4, CSIDL_DESKTOP = 0
        struct.pack_into('<H', root, 0, 3)
        hwnd = ctypes.c_long()
        hr = _fn(sw, 15, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                 ctypes.POINTER(ctypes.c_long), ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
            sw, ctypes.byref(loc), ctypes.byref(root), SWC_DESKTOP, ctypes.byref(hwnd),
            SWFO_NEEDDISPATCH, ctypes.byref(disp))
        if hr != 0 or not disp.value:
            return None, (0, 0), None

        iid_sp = winicons._guid(IID_IServiceProvider)
        hr = _fn(disp, 0, ctypes.c_long, ctypes.POINTER(winicons.GUID), ctypes.POINTER(ctypes.c_void_p))(
            disp, ctypes.byref(iid_sp), ctypes.byref(sp))
        if hr != 0 or not sp.value:
            return None, (0, 0), None

        sid = winicons._guid(SID_STopLevelBrowser)
        iid_browser = winicons._guid(IID_IShellBrowser)
        hr = _fn(sp, 3, ctypes.c_long, ctypes.POINTER(winicons.GUID), ctypes.POINTER(winicons.GUID),
                 ctypes.POINTER(ctypes.c_void_p))(
            sp, ctypes.byref(sid), ctypes.byref(iid_browser), ctypes.byref(browser))
        if hr != 0 or not browser.value:
            return None, (0, 0), None

        hr = _fn(browser, 15, ctypes.c_long, ctypes.POINTER(ctypes.c_void_p))(
            browser, ctypes.byref(view))
        if hr != 0 or not view.value:
            return None, (0, 0), None

        # 桌面列表窗口矩形
        defview = ctypes.c_void_p()
        try:
            _fn(view, 3, ctypes.c_long, ctypes.POINTER(ctypes.c_void_p))(view, ctypes.byref(defview))
        except Exception:
            defview = ctypes.c_void_p()
        origin = (0, 0)
        rect_out = None
        if defview.value:
            lv = user32.FindWindowExW(defview, None, 'SysListView32', None)
            rc = wintypes.RECT()
            if lv and user32.GetWindowRect(lv, ctypes.byref(rc)):
                origin = (rc.left, rc.top)
                rect_out = (rc.left, rc.top, rc.right, rc.bottom)

        iid_fv = winicons._guid(IID_IFolderView)
        hr = _fn(view, 0, ctypes.c_long, ctypes.POINTER(winicons.GUID), ctypes.POINTER(ctypes.c_void_p))(
            view, ctypes.byref(iid_fv), ctypes.byref(fv))
        if hr != 0 or not fv.value:
            return None, origin, rect_out

        count = ctypes.c_int(0)
        hr = _fn(fv, 7, ctypes.c_long, ctypes.c_ulong, ctypes.POINTER(ctypes.c_int))(
            fv, SVGIO_ALLVIEW, ctypes.byref(count))
        if hr != 0:
            return None, origin, rect_out

        items = []
        n = min(count.value, 2000)
        for i in range(n):
            pidl = ctypes.c_void_p()
            hr = _fn(fv, 6, ctypes.c_long, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                fv, i, ctypes.byref(pidl))
            if hr != 0 or not pidl.value:
                continue
            try:
                pt = _POINT()
                hr = _fn(fv, 11, ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_POINT))(
                    fv, pidl, ctypes.byref(pt))
                if hr != 0:
                    continue
                name = _name_from_pidl(pidl, SIGDN_NORMALDISPLAY)
                key = _name_from_pidl(pidl, SIGDN_DESKTOPABSOLUTEPARSING)
                items.append({'name': name, 'key': key, 'x': pt.x, 'y': pt.y})
            finally:
                try:
                    ole32.CoTaskMemFree(pidl)
                except Exception:
                    pass
        return items, origin, rect_out
    except Exception:
        return None, (0, 0), None
    finally:
        for p in (fv, view, browser, sp, disp, sw):
            _release(p)


# ----------------------------------------------------------------------------
# 壁纸遮罩
# ----------------------------------------------------------------------------
def _reg(path, name, default=''):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            v, _t = winreg.QueryValueEx(k, name)
            return v
    except Exception:
        return default


def wallpaper_info():
    """返回 (壁纸路径, 铺法 style, 是否平铺, 背景色 QColor)"""
    bg = QColor(0, 0, 0)
    try:
        parts = str(_reg(r'Control Panel\Colors', 'Background', '')).split()
        if len(parts) == 3:
            bg = QColor(int(parts[0]), int(parts[1]), int(parts[2]))
    except Exception:
        pass
    path = str(_reg(r'Control Panel\Desktop', 'WallPaper', ''))
    style = 10
    tile = False
    try:
        style = int(_reg(r'Control Panel\Desktop', 'WallpaperStyle', '10'))
    except Exception:
        style = 10
    tile = str(_reg(r'Control Panel\Desktop', 'TileWallpaper', '0')) == '1'
    if not path or not os.path.isfile(path):
        tp = os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Themes\TranscodedWallpaper')
        if os.path.isfile(tp):
            path = tp
    return path, style, tile, bg


_wall_cache = {}


def compose_wallpaper(w, h):
    """按系统壁纸铺法合成一张 w x h 的遮罩图（带缓存）；失败返回 None（用纯色）"""
    path, style, tile, bg = wallpaper_info()
    try:
        mtime = os.path.getmtime(path) if path and os.path.isfile(path) else 0
    except Exception:
        mtime = 0
    ckey = (w, h, path, mtime, style, tile, bg.rgb())
    hit = _wall_cache.get(ckey)
    if hit is not None:
        return hit
    img = QImage()
    if path and os.path.isfile(path):
        img = QImage(path)
    pm = QPixmap(w, h)
    pm.fill(bg)
    if img.isNull() or img.width() < 1 or img.height() < 1:
        return pm
    p = QPainter(pm)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.setClipRect(0, 0, w, h)
    iw, ih = float(img.width()), float(img.height())
    mw, mh = float(w), float(h)
    if tile:
        for y in range(0, int(mh), int(ih)):
            for x in range(0, int(mw), int(iw)):
                p.drawImage(x, y, img)
    elif style == 2:            # 拉伸
        p.drawImage(QRectF(0, 0, mw, mh), img, QRectF(0, 0, iw, ih))
    elif style == 0:            # 居中
        p.drawImage(QRectF((mw - iw) / 2, (mh - ih) / 2, iw, ih), img, QRectF(0, 0, iw, ih))
    elif style == 6:            # 适应
        k = min(mw / iw, mh / ih)
        dw, dh = iw * k, ih * k
        p.drawImage(QRectF((mw - dw) / 2, (mh - dh) / 2, dw, dh), img, QRectF(0, 0, iw, ih))
    else:                       # 填充 / 跨区
        k = max(mw / iw, mh / ih)
        dw, dh = iw * k, ih * k
        p.drawImage(QRectF((mw - dw) / 2, (mh - dh) / 2, dw, dh), img, QRectF(0, 0, iw, ih))
    p.end()
    _wall_cache.clear()
    _wall_cache[ckey] = pm
    return pm


def desktop_icon_size():
    """读取系统桌面图标大小（逻辑像素），默认 48"""
    try:
        v = _reg(r'Software\Microsoft\Windows\Shell\Bags\1\Desktop', 'IconSize', None)
        if isinstance(v, int) and 16 <= v <= 256:
            return v
    except Exception:
        pass
    return 48
