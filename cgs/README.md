# 计算机图形学课程设计 · 棱镜密室 PRISM VAULT

> 不用任何图形库图元，从零手写光栅化算法绘制的等距视角密室解谜游戏。
> 所有像素写入一块 1280×800 的 RGB8 帧缓冲；OpenGL 3.3 只做最后一件事——把帧缓冲当纹理贴到全屏四边形上。

![算法演示板](prism-vault/docs/screenshots/00_algorithms.png)

---

## 一、项目功能

**棱镜密室**是一款等距（Isometric）视角的图形学解谜小游戏，包含完整的剧情、谜题与交互界面。

- **场景**：黄昏海景窗、会呼吸闪烁的玻璃壁灯、墙裙与腰线、灰泥颗粒、地板暖光与传送门冷光光池、窗光柱浮尘、四角暗角。
- **剧情**：序章《第七层》4 页 + 尾声《走进清晨》3 页 + 通关总结页《灯还亮着》，7 幅插画全部由手写图元绘制，无图片素材；支持打字机效果、翻页与跳过。
- **谜题一 · 以太核心**：点击晶体，用 `A/D` 偏航、`W/S` 俯仰、`Q/E` 翻滚（每步 15°）将三轴对齐。
- **谜题二 · 光路中继**：点击光球，用 `1` `2` `3`（或点击镜面）让三面镜子每次顺时针旋转 45°（四档 `\` `|` `/` `—`，从初始位置每面需转 2 次），把光束引导到接收器。
- **谜题三 · 棱镜柱**：点击房间中央的八棱柱，用 `1` `2` `3`（或点击色环）旋转上/中/下三枚棱镜环，转到青 / 琥珀 / 米白（对应墙上符文横幅顺序）。
- **交互**：三道封印全部完成后传送门充能展开，点击进入通关；`TAB` 半调/蓝图模式切换、`H` 提示、`F1` 生存手册、`F2` 分辨率、`F11` 全屏、`R` 重开、`ESC` 返回。

完整玩法见 [玩法介绍.md](prism-vault/docs/玩法介绍.md)。

| 按键 | 作用 |
| --- | --- |
| 鼠标左键 | 点击物体 / 按钮 / 镜面 / 色环（标题页点“推开那扇门”进入） |
| `Space` / `Enter` / `→` | 序章与尾声翻页 |
| `ESC` | 全屏下在标题页/房间先退出全屏（不退出游戏）；跳过 / 关闭弹窗 / 返回；窗口模式标题页退出 |
| `TAB` | 半调模式 ↔ 蓝图模式 |
| `H` | 提示 |
| `F1` | 生存手册 |
| `F2` / `F11` | 循环切换预设分辨率（全屏下按 `F2` 退回窗口切档）/ 全屏切换（游戏窗口自动保持输入法英文状态，避免中文输入法吞键） |
| `R` | 重开本局 |
| 核心弹窗 | `A/D` 偏航、`W/S` 俯仰、`Q/E` 翻滚 |
| 光路弹窗 | `1` `2` `3` 或点击：镜面 A/B/C 每次顺时针旋转 45°（四档，每面需转 2 次） |
| 棱镜柱弹窗 | `1` `2` `3` 旋转上/中/下棱镜环（青→琥珀→米白→珊瑚循环） |

---

## 二、实现方法

### 渲染管线

```
手写光栅化算法 ──► 1280×800 RGB8 帧缓冲 ──► OpenGL 3.3 纹理 ──► 全屏四边形上屏
```

所有图元、文字、场景、UI 均由 `prism/raster.py` 逐像素写入帧缓冲，不调用任何图形库的画线/画圆/填充函数；只有最终上屏借助 OpenGL 把一个全屏四边形贴纹理。

### 算法清单（对应课程内容）

| 模块 | 实现方法 |
| --- | --- |
| 直线 | Bresenham 整数算法；`width>1` 用垂直偏移多条平行线 + 圆帽；支持 alpha 混合 |
| 圆 | 中点圆算法八向对称；圆盘用 `isqrt(r²−dy²)` 求每行跨度填充 |
| 椭圆 | 中点椭圆算法（两区域）；多宽度同心椭圆 |
| 多边形填充 | 扫描线算法：边表（ET）+ 活动边表（AET），奇偶规则，支持凹多边形与竖向渐变；倒角多边形 |
| 字符生成 | 手写 5×7 点阵字库（A–Z、0–9、标点、控制符号），按位放大；中文用系统字体二值化为 1-bit 游程缓存，同一像素矩形例程绘制 |
| 二维裁剪 | Cohen–Sutherland、Liang–Barsky（传送门光芒裁到安全视口）、Sutherland–Hodgman（多边形裁剪） |
| 形体表示 | 长方体、正 n 棱柱（八棱带凹槽立柱）、正二十面体（黄金比例顶点 → 20 个外法向三角面 / 30 条棱） |
| 图形变换 | 3×3：平移、旋转、缩放、错切、对称；4×4：绕 X/Y/Z 旋转、平移、缩放、欧拉角 `Rz(yaw)·Rx(pitch)·Ry(roll)`、方向向量变换 |
| 三维显示 | 等距正交投影、背面剔除、Lambert 漫反射、画家算法深度排序、线框/幽灵叠加、径向光晕（numpy 掩码混合） |

### 目录结构

```
cgs/
├── README.md                     本文件
└── prism-vault/
    ├── main.py                   入口（游戏 / --gl-test / --windowed）
    ├── play.bat                  Windows 一键启动
    ├── requirements.txt
    ├── prism/
    │   ├── raster.py            帧缓冲 + 全部 2D 图元与裁剪算法
    │   ├── transform.py         3×3 / 4×4 齐次矩阵、欧拉角、等距投影器
    │   ├── font.py              手写 5×7 点阵 ROM + 离线中文字形图集加载 + 混排排版
    │   ├── glyphs.dat           离线烘焙中文点阵图集（运行时零 Pillow/FreeType）
    │   ├── meshes.py            长方体 / 正棱柱 / 正二十面体、Lambert 着色、画家算法
    │   ├── theme.py             调色板
    │   ├── ui.py                面板、胶囊、按钮、键帽等控件（全部由图元拼出）
    │   ├── room.py              等距石室场景：静态缓存 + 动态层（传送门/晶体/光路/棱镜柱）
    │   ├── story.py             剧情层：序章 4 页 + 尾声 3 页，7 幅纯图元插画
    │   ├── overlays.py          HUD、标题页、核心/光路/棱镜柱弹窗、设置、手册、通关总结页
    │   ├── game.py              状态机、三处解谜规则、输入处理
    │   └── glview.py            GLFW 窗口 + GLSL 330 着色器 + 单四边形贴图（帧边界应用显示切换）
    ├── tools/make_screenshots.py 算法演示板与截图生成脚本
    ├── tools/gen_glyphs.py       离线烘焙中文点阵图集（改动中文文案后运行）
    ├── tools/acceptance.py       无窗口全流程验收脚本
    ├── tests/                    73 项自动化测试
    └── docs/
        ├── 玩法介绍.md
        └── screenshots/          运行效果截图
```

---

## 三、运行效果

| | |
| --- | --- |
| ![标题页](prism-vault/docs/screenshots/01_start.png) 标题页 | ![密室](prism-vault/docs/screenshots/02_room.png) 密室场景 |
| ![序章](prism-vault/docs/screenshots/01a_prologue_1.png) 序章插画 | ![蓝图](prism-vault/docs/screenshots/03_blueprint.png) 蓝图模式 |
| ![以太核心](prism-vault/docs/screenshots/04_core.png) 封印一：以太核心 | ![核心对齐](prism-vault/docs/screenshots/05_core_aligned.png) 三轴对齐 |
| ![光路中继](prism-vault/docs/screenshots/06_relay.png) 封印二：光路中继 | ![光路接通](prism-vault/docs/screenshots/07_relay_solved.png) 光路接通 |
| ![棱镜柱](prism-vault/docs/screenshots/07b_pillar.png) 封印三：棱镜柱 | ![棱镜柱校准](prism-vault/docs/screenshots/07c_pillar_solved.png) 棱镜环校准完成 |
| ![传送门](prism-vault/docs/screenshots/08_portal_open.png) 三封印后传送门展开 | ![通关总结](prism-vault/docs/screenshots/09_win.png) 通关总结《灯还亮着》 |
| ![生存手册](prism-vault/docs/screenshots/10_manual.png) 生存手册 | ![算法演示板](prism-vault/docs/screenshots/00_algorithms.png) 算法演示板 |

`prism-vault/docs/screenshots/gl_live.png` 为经 OpenGL 纹理上屏后 `glReadPixels` 回读得到的真实画面。

---

## 四、运行方式

环境：Python 3.10+、numpy、PyOpenGL、glfw；需要支持 OpenGL 3.3 Core 的显卡驱动（Pillow 仅用于开发截图工具、测试与图集烘焙，游戏运行时不加载）。

```bash
cd prism-vault
pip install -r requirements.txt
python main.py                       # 打开游戏窗口（Windows 也可双击 play.bat）
python main.py --gl-test             # 无窗口渲染一帧 → OpenGL 回读校验
python -m unittest discover -s tests # 73 项自动化测试
python tools/acceptance.py           # 全流程验收（10 步）
```

详细技术说明见 [prism-vault/README.md](prism-vault/README.md)。
