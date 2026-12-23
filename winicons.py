# -*- coding: utf-8 -*-
"""
Windows 图标来源：桌面真实图标 + 已安装应用图标
  1. 先取真实桌面图标：个人桌面 + 公共桌面（跳过隐藏/系统文件，按名称排序）
  2. 不够时向已安装应用"借"图标：枚举 shell:AppsFolder（含商店应用），
     失败或数量不足时回退扫描开始菜单 .lnk
  3. 图标图片统一走 IShellItemImageFactory::GetImage(256px)，失败回退 Qt 图标
"""
import os
import ctypes
import uuid
from ctypes import wintypes

from PySide6.QtCore import QFileInfo, QSize
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor
from PySide6.QtWidgets import QFileIconProvider

ole32 = ctypes.windll.ole32
shell32 = ctypes.windll.shell32
gdi32 = ctypes.windll.gdi32
user32 = ctypes.windll.user32

# 常量
SIGDN_NORMALDISPLAY = 0
SIIGBF_RESIZETOFIT = 0x00
SIIGBF_ICONONLY = 0x04
DIB_RGB_COLORS = 0
MAX_ICON = 256

IID_IShellItem = '43826d1e-e718-42ee-bc55-a1e261c37bfe'
IID_IShellItemImageFactory = 'bcc18b79-ba16-442f-80c4-8a59c30c463b'
IID_IEnumShellItems = '70629033-e363-4a28-a567-0db78006e6d7'
BHID_EnumItems = '94f60519-2850-4924-aa5a-d15e84868039'

SKIP_WORDS = ('uninstall', '卸载', 'readme', 'help', '帮助', 'manual', '手册',
              'documentation', '文档', 'license', '许可', 'website', '网站',
              'release notes', '更新日志', 'feedback', '反馈', 'repair', '修复',
              '修复工具', '自述')


class GUID(ctypes.Structure):
    _fields_ = [('Data1', ctypes.c_ulong), ('Data2', ctypes.c_ushort),
                ('Data3', ctypes.c_ushort), ('Data4', ctypes.c_ubyte * 8)]


def _guid(s):
    u = uuid.UUID(s)
    g = GUID()
    g.Data1 = u.time_low
    g.Data2 = u.time_mid
    g.Data3 = u.time_hi_version
    for i, b in enumerate(u.bytes[8:]):
        g.Data4[i] = b
    return g


class SIZE(ctypes.Structure):
    _fields_ = [('cx', ctypes.c_long), ('cy', ctypes.c_long)]


class BITMAP(ctypes.Structure):
    _fields_ = [('bmType', ctypes.c_long), ('bmWidth', ctypes.c_long), ('bmHeight', ctypes.c_long),
                ('bmWidthBytes', ctypes.c_long), ('bmPlanes', wintypes.WORD),
                ('bmBitsPixel', wintypes.WORD), ('bmBits', ctypes.c_void_p)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wintypes.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD),
                ('biCompression', wintypes.DWORD), ('biSizeImage', wintypes.DWORD),
                ('biXPelsPerMeter', ctypes.c_long), ('biYPelsPerMeter', ctypes.c_long),
                ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD)]


shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                                                ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.GetObjectW.argtypes = [wintypes.HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
gdi32.GetObjectW.restype = ctypes.c_int
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
gdi32.GetDIBits.restype = ctypes.c_int
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]

_vt_cache = {}


def _vt(ptr):
    return ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents


def _fn(ptr, index, restype, *argtypes):
    proto = (restype, ctypes.c_void_p) + argtypes
    return ctypes.WINFUNCTYPE(*proto)(_vt(ptr)[index])


def _release(ptr):
    if ptr:
        try:
            _fn(ptr, 2, ctypes.c_ulong)(ptr)
        except Exception:
            pass


def item_from_path(path):
    """SHCreateItemFromParsingName -> IShellItem 指针（失败返回 None）"""
    psi = ctypes.c_void_p()
    iid = _guid(IID_IShellItem)
    hr = shell32.SHCreateItemFromParsingName(path, None, ctypes.byref(iid), ctypes.byref(psi))
    if hr != 0 or not psi.value:
        return None
    return psi


def item_name(item):
    """IShellItem::GetDisplayName(SIGDN_NORMALDISPLAY)"""
    psz = ctypes.c_wchar_p()
    try:
        hr = _fn(item, 5, ctypes.c_long, ctypes.c_int, ctypes.POINTER(ctypes.c_wchar_p))(
            item, SIGDN_NORMALDISPLAY, ctypes.byref(psz))
        if hr != 0 or not psz.value:
            return ''
        name = psz.value
        ole32.CoTaskMemFree(psz)
        return name
    except Exception:
        return ''


def hbitmap_to_qimage(hbm):
    bm = BITMAP()
    if not gdi32.GetObjectW(hbm, ctypes.sizeof(bm), ctypes.byref(bm)):
        return None
    w, h = int(bm.bmWidth), int(bm.bmHeight)
    if w <= 0 or h <= 0 or w > 4096 or h > 4096:
        return None
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = w
    bi.biHeight = -h            # top-down
    bi.biPlanes = 1
    bi.biBitCount = 32
    bi.biCompression = 0        # BI_RGB
    buf = ctypes.create_string_buffer(w * h * 4)
    hdc = user32.GetDC(None)
    try:
        lines = gdi32.GetDIBits(hdc, hbm, 0, h, buf, ctypes.byref(bi), DIB_RGB_COLORS)
    finally:
        user32.ReleaseDC(None, hdc)
    if not lines:
        return None
    img = QImage(buf, w, h, w * 4, QImage.Format_ARGB32_Premultiplied).copy()
    return img


def item_image(item, px=MAX_ICON, icon_only=True):
    """IShellItemImageFactory::GetImage -> QPixmap（失败返回 None）"""
    factory = ctypes.c_void_p()
    iid = _guid(IID_IShellItemImageFactory)
    try:
        hr = _fn(item, 0, ctypes.c_long, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
            item, ctypes.byref(iid), ctypes.byref(factory))
    except Exception:
        return None
    if hr != 0 or not factory.value:
        return None
    hbm = ctypes.c_void_p()
    sz = SIZE(px, px)
    got = None
    try:
        try:
            hr = _fn(factory, 3, ctypes.c_long, SIZE, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(
                factory, sz, SIIGBF_ICONONLY if icon_only else SIIGBF_RESIZETOFIT, ctypes.byref(hbm))
        except Exception:
            hr = -1
        if (hr != 0 or not hbm.value) and not icon_only:
            try:
                hr = _fn(factory, 3, ctypes.c_long, SIZE, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(
                    factory, sz, SIIGBF_ICONONLY, ctypes.byref(hbm))
            except Exception:
                hr = -1
        if hr == 0 and hbm.value:
            img = hbitmap_to_qimage(hbm)
            if img is not None and not img.isNull():
                got = QPixmap.fromImage(img.convertToFormat(QImage.Format_ARGB32))
    finally:
        if hbm.value:
            gdi32.DeleteObject(hbm)
        _release(factory)
    return got


_path_icon_cache = {}


def normalize_icon(pm, fill=0.96):
    """把带透明留白的图标裁到内容边界再放大填满画布，避免有些图标显得偏小"""
    if pm is None or pm.isNull():
        return pm
    img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    if w < 4 or h < 4:
        return pm
    try:
        raw = bytes(img.constBits())
        stride = img.bytesPerLine()
    except Exception:
        return pm
    bbox = None
    # 用较高阈值找主体（排除图标四周 1~2px 的极淡边缘噪声），找不到再放宽
    for thr in (100, 24):
        minx, miny, maxx, maxy = w, h, -1, -1
        for y in range(h):
            row = y * stride
            for x in range(w):
                if raw[row + x * 4 + 3] > thr:
                    if x < minx: minx = x
                    if x > maxx: maxx = x
                    if y < miny: miny = y
                    if y > maxy: maxy = y
        if maxx >= 0:
            bbox = (minx, miny, maxx, maxy)
            break
    if bbox is None:
        return pm
    minx, miny, maxx, maxy = bbox
    cw = maxx - minx + 1
    ch = maxy - miny + 1
    if cw >= w * 0.90 and ch >= h * 0.90:
        return pm
    crop = img.copy(minx, miny, cw, ch)
    target = w * fill
    k = min(target / cw, target / ch)
    nw = max(1, int(round(cw * k)))
    nh = max(1, int(round(ch * k)))
    scaled = crop.scaled(nw, nh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QImage(w, w, QImage.Format_ARGB32)
    out.fill(Qt.transparent)
    pp = QPainter(out)
    pp.setRenderHint(QPainter.SmoothPixmapTransform, True)
    pp.drawImage((w - nw) // 2, (w - nh) // 2, scaled)
    pp.end()
    return QPixmap.fromImage(out)


def path_icon(path, px=MAX_ICON, icon_only=True):
    """路径 -> QPixmap：优先 Shell 大图标，失败回退 Qt 图标（带缓存，避免重复取图卡顿）"""
    key = (path, px, icon_only)
    if key in _path_icon_cache:
        return _path_icon_cache[key]
    item = item_from_path(path)
    pm = None
    if item is not None:
        pm = item_image(item, px, icon_only)
        _release(item)
    if pm is None or pm.isNull():
        try:
            ic = QFileIconProvider().icon(QFileInfo(path))
            if not ic.isNull():
                pm = ic.pixmap(QSize(64, 64))
        except Exception:
            pm = None
    if pm is not None and not pm.isNull():
        pm = normalize_icon(pm)
    if len(_path_icon_cache) > 800:
        _path_icon_cache.clear()
    _path_icon_cache[key] = pm
    return pm


# ----------------------------------------------------------------------------
# 桌面图标
# ----------------------------------------------------------------------------
def desktop_dirs():
    out = []
    for key in ('USERPROFILE',):
        pass
    home = os.path.expanduser('~')
    cands = [os.path.join(home, 'Desktop'), os.path.join(os.environ.get('PUBLIC', ''), 'Desktop')]
    for d in cands:
        if d and os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def list_desktop():
    """返回 [(name, path)]：真实桌面上的文件/快捷方式，跳过隐藏与系统文件"""
    out = []
    seen = set()
    for d in desktop_dirs():
        try:
            names = sorted(os.listdir(d), key=lambda s: s.lower())
        except Exception:
            continue
        for fn in names:
            if fn.lower() == 'desktop.ini':
                continue
            p = os.path.join(d, fn)
            try:
                attrs = os.stat(p).st_file_attributes
                if attrs & 0x2 or attrs & 0x4:      # HIDDEN | SYSTEM
                    continue
            except Exception:
                pass
            key = fn.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append((os.path.splitext(fn)[0], p))
    return out


# ----------------------------------------------------------------------------
# 借用已安装应用图标
# ----------------------------------------------------------------------------
def good_guest_name(name):
    n = (name or '').strip()
    if not n or len(n) > 60:
        return False
    low = n.lower()
    for w in SKIP_WORDS:
        if w in low:
            return False
    if low.endswith(('.txt', '.chm', '.html', '.htm', '.url', '.ini', '.pdf', '.xml')):
        return False
    if 'http' in low:
        return False
    return True


def list_appsfolder(limit=600):
    """枚举 shell:AppsFolder（开始菜单所有应用，含商店应用）"""
    out = []
    folder = item_from_path('shell:AppsFolder')
    if folder is None:
        return out
    enum_ptr = ctypes.c_void_p()
    bhid = _guid(BHID_EnumItems)
    iid = _guid(IID_IEnumShellItems)
    hr = -1
    try:
        hr = _fn(folder, 3, ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(GUID),
                 ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
            folder, None, ctypes.byref(bhid), ctypes.byref(iid), ctypes.byref(enum_ptr))
    except Exception:
        hr = -1
    if hr != 0 or not enum_ptr.value:
        _release(folder)
        return out
    try:
        item = ctypes.c_void_p()
        fetched = ctypes.c_ulong(0)
        guard = 0
        while guard < 4000 and len(out) < limit:
            guard += 1
            hr = _fn(enum_ptr, 3, ctypes.c_long, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p),
                     ctypes.POINTER(ctypes.c_ulong))(enum_ptr, 1, ctypes.byref(item), ctypes.byref(fetched))
            if hr != 0 or not fetched.value or not item.value:
                break
            name = item_name(item)
            if good_guest_name(name):
                out.append((name, item))
            else:
                _release(item)
            item = ctypes.c_void_p()
    finally:
        _release(enum_ptr)
        _release(folder)
    return out


def list_startmenu_lnk():
    """回退：扫描开始菜单快捷方式"""
    out = []
    roots = [
        os.path.join(os.environ.get('ProgramData', ''), r'Microsoft\Windows\Start Menu\Programs'),
        os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs'),
    ]
    seen = set()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root):
            for f in fn:
                if not f.lower().endswith('.lnk'):
                    continue
                name = os.path.splitext(f)[0]
                if not good_guest_name(name) or name.lower() in seen:
                    continue
                seen.add(name.lower())
                out.append((name, os.path.join(dp, f)))
    out.sort(key=lambda t: t[0].lower())
    return out


# ----------------------------------------------------------------------------
# 统一入口
# ----------------------------------------------------------------------------
def load_icons(max_total=260, log=None):
    """
    返回 [(name, QPixmap, is_guest)]
    顺序：桌面图标优先，其次借用已安装应用图标（按名称去重）
    """
    result = []
    used_names = set()

    def add(name, pm, guest):
        if pm is None or pm.isNull() or pm.width() < 8:
            return False
        key = name.strip().lower()
        if key in used_names:
            return False
        used_names.add(key)
        result.append((name, pm, guest))
        return True

    # 1) 真实桌面图标
    for name, path in list_desktop():
        if len(result) >= max_total:
            break
        pm = path_icon(path, MAX_ICON, icon_only=True)
        add(name, pm, False)

    if log:
        log('桌面图标: %d' % len(result))

    # 2) 借用 shell:AppsFolder
    guests = list_appsfolder(limit=500)
    items = guests
    for name, item in items:
        if len(result) >= max_total:
            break
        try:
            key = name.strip().lower()
            if key in used_names:
                continue
            pm = item_image(item, MAX_ICON, icon_only=True)
            add(name, pm, True)
        finally:
            _release(item)

    if len(result) < 8 or len(guests) == 0:
        # 回退：开始菜单快捷方式
        for name, path in list_startmenu_lnk():
            if len(result) >= max_total:
                break
            pm = path_icon(path, MAX_ICON, icon_only=True)
            add(name, pm, True)

    if log:
        log('合计: %d（其中借用 %d）' % (len(result), sum(1 for r in result if r[2])))
    return result


def com_init():
    try:
        ole32.CoInitializeEx(None, 0x2)
    except Exception:
        pass
