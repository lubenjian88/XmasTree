# XmasTree

把桌面图标聚拢装进礼盒，打开后播放一棵粒子圣诞树（Windows 桌面小工具）。

![预览](screenshot.jpg)

## 特性

- 摇鼠标 / 全局快捷键触发：真实桌面图标螺旋聚拢，旋入粉色礼盒
- 礼盒开盖、星光爆开，自动全屏播放圣诞贺卡（粒子圣诞树）
- 支持自定义礼盒大小、动画时长、发光强度、图标大小、雪花数量
- 再次摇晃鼠标 / 按快捷键即可关闭贺卡回到桌面

## 使用

1. 到 Releases 下载 `XmasTree.exe`（Windows 10/11 64 位，无需 Python）
2. 双击运行，常驻右下角托盘并弹出设置
3. 大幅晃动鼠标，或按 `Ctrl+Alt+Shift+T`（可在设置中自定义）
4. 贺卡播放中按 `Alt+F4` 关闭；退出：托盘右键 → 退出

## 从源码构建

```bash
pip install -r requirements.txt
python christmas_tree.py
build.bat
```

## 开发者

- 开发者：7513
- 交流群：2169080415
- 抖音：lubenjian88

## License

[MIT](LICENSE)
