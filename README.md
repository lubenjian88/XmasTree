# XmasTree

把桌面图标变成一颗可旋转的粒子圣诞树（Windows 桌面小工具）。

![预览](screenshot.jpg)

## 特性

- 真实桌面图标原位起飞，聚成 3D 粒子圣诞树，不修改桌面文件
- 粒子树体 / 彩灯 / 树顶星 / 飘雪 / 白色粒子树桩 / 自定义粒子文案
- 摇晃鼠标或全局快捷键触发，再次触发收回
- 鼠标位置跟随视角，拖动旋转带惯性，单击放烟花
- Material 3 风格设置面板，40+ 项参数实时生效并自动保存

## 使用

1. 到 Releases 下载 `XmasTree.exe`（Windows 10/11 64 位，无需 Python）
2. 双击运行，常驻右下角托盘并弹出设置
3. 大幅晃动鼠标，或按 `Ctrl+Alt+Shift+T`（可在设置中自定义）
4. 退出：托盘右键 → 退出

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
