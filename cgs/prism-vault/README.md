# 棱镜密室 PRISM VAULT

> 计算机图形学课程设计：**不用任何图形库图元**，从零手写光栅化算法画出的等距视角密室解谜游戏。
> 所有像素写入一块 1280×800 的 RGB8 帧缓冲；OpenGL 3.3 只做最后一件事——把帧缓冲当纹理贴到一个全屏四边形上。

![算法演示板](docs/screenshots/00_algorithms.png)

## 快速开始

```bash
pip install -r requirements.txt
python main.py            # 打开游戏窗口（Windows 也可以双击 play.bat）
python main.py --gl-test  # 无窗口渲染一帧 → OpenGL 回读校验 → 保存 docs/screenshots/gl_live.png
python -m unittest discover -s tests   # 51 项自动化测试
python tools/make_screenshots.py       # 重新生成 docs/screenshots/ 下的全部截图
```

环境：Python 3.10+、numpy、Pillow、PyOpenGL、glfw；需要支持 OpenGL 3.3 Core 的显卡驱动。

## 怎么玩

详见 **[docs/玩法介绍.md](docs/玩法介绍.md)**（含剧情、界面说明、完整通关流程与速查表）。一句话版本：

0. 标题页点“推开那扇门”（或按 `Enter`）→ 阅读四页**序章**（`Space`/点击翻页，`ESC` 跳过）→ 进入第七密室。
1. 点右侧**晶体** → 按 `D`×4、`S`×2、`E`×3 对齐三轴 → 核心同步。
2. 点左侧**光球** → 按 `1`、`2`、`3` 把镜子翻成 `/ / \` → 光束命中接收器。
3. 等**传送门**充能展开后点击它 → 观看三页**尾声** → 通关总结页《灯还亮着》。

| 按键 | 作用 |
| --- | --- |
| 鼠标左键 | 点击物体 / 按钮 / 镜面 |
| `Space` / `Enter` / `→` | 序章与尾声翻页（文字没打完时第一次按下先显示整页） |
| `ESC` | 序章/尾声跳过；关闭弹窗 / 返回上一级；标题页退出 |
| `TAB` | 半调模式 ↔ 蓝图模式 |
| `H` | 提示（房间标注 + 弹窗内精确提示） |
| `F1` | 生存手册（目标、操作、渲染管线） |
| `R` | 重开本局 |
| 核心弹窗 | `A/D` 偏航、`W/S` 俯仰、`Q/E` 翻滚（每步 15°） |
| 光路弹窗 | `1` `2` `3` 翻转镜面 A/B/C |

## 截图

| | |
| --- | --- |
| ![标题页](docs/screenshots/01_start.png) 标题页 | ![房间](docs/screenshots/02_room.png) 密室场景（黄昏窗景、壁灯、浮尘） |
| ![序章一](docs/screenshots/01a_prologue_1.png) 序章 · 第七层 | ![序章二](docs/screenshots/01b_prologue_2.png) 序章 · 最后一个黄昏 |
| ![序章三](docs/screenshots/01c_prologue_3.png) 序章 · 回到第七层 | ![序章四](docs/screenshots/01d_prologue_4.png) 序章 · 把光点亮 |
| ![核心](docs/screenshots/04_core.png) 封印一：以太核心 | ![核心对齐](docs/screenshots/05_core_aligned.png) 三轴对齐、锁定中 |
| ![光路](docs/screenshots/06_relay.png) 封印二：光路中继 | ![光路接通](docs/screenshots/07_relay_solved.png) 光路已接通 |
| ![传送门](docs/screenshots/08_portal_open.png) 传送门展开（提示标注） | ![蓝图](docs/screenshots/03_blueprint.png) 蓝图模式 |
| ![尾声一](docs/screenshots/09a_epilogue_1.png) 尾声 · 门醒了 | ![尾声二](docs/screenshots/09b_epilogue_2.png) 尾声 · 门框上的字 |
| ![尾声三](docs/screenshots/09c_epilogue_3.png) 尾声 · 走进清晨 | ![结算](docs/screenshots/09_win.png) 通关总结《灯还亮着》 |
| ![手册](docs/screenshots/10_manual.png) 生存手册 | ![算法板](docs/screenshots/00_algorithms.png) 算法演示板 |

`docs/screenshots/gl_live.png` 是通过 OpenGL 纹理上屏后 `glReadPixels` 回读得到的真实画面（`--gl-test` 生成）。

## 目录结构

```
prism-vault/
├── main.py                  入口（游戏 / --gl-test / --windowed）
├── play.bat                 Windows 一键启动
├── requirements.txt
├── prism/
│   ├── raster.py            帧缓冲 + 全部 2D 图元与裁剪算法
│   ├── transform.py         3×3 / 4×4 齐次矩阵、欧拉角、等距投影器
│   ├── font.py              手写 5×7 点阵 ROM + 中文点阵缓存 + 混排排版
│   ├── meshes.py            长方体 / 正棱柱 / 正二十面体、Lambert 着色、画家算法
│   ├── theme.py             调色板
│   ├── ui.py                面板、胶囊、按钮、键帽等控件（全部由图元拼出）
│   ├── room.py              等距石室场景：静态缓存（黄昏窗景/壁灯/护墙板/暗角）+ 动态层（传送门/晶体/光路/浮尘/提示）
│   ├── story.py             剧情层：序章 4 页 + 尾声 3 页，7 幅纯图元手绘插画、打字机排版、翻页与跳过
│   ├── overlays.py          HUD、标题页、核心弹窗、光路弹窗、手册、通关总结页
│   ├── game.py              状态机（start → intro → playing → ending → won）、谜题规则、输入处理
│   └── glview.py            GLFW 窗口 + GLSL 330 着色器 + 单四边形贴图
├── tools/make_screenshots.py 算法演示板与全部截图的生成脚本
├── tests/
│   ├── test_raster.py       16 项：直线/圆/椭圆/填充/裁剪/矩阵/多面体/字库
│   ├── test_gameplay.py     24 项：点击按键驱动的完整通关、序章/尾声导航、镜像枚举、渲染耗时
│   └── test_font.py         11 项：混排宽度、中文点阵、对齐、阴影
└── docs/
    ├── 玩法介绍.md
    └── screenshots/
```

## 算法清单（对应课程内容）

| 模块 | 实现 |
| --- | --- |
| 直线 | Bresenham 整数算法；`width>1` 用垂直偏移多条平行线 + 圆帽；支持 alpha 混合 |
| 圆 | 中点圆算法八向对称；圆盘用 `isqrt(r²−dy²)` 求每行跨度填充 |
| 椭圆 | 中点椭圆算法（两区域）；多宽度同心椭圆 |
| 多边形填充 | 扫描线算法：边表（ET）+ 活动边表（AET），奇偶规则，支持凹多边形与竖向渐变；倒角多边形 |
| 字符生成 | 手写 5×7 点阵字库（A–Z、0–9、标点、控制符号），按位放大；中文用系统字体二值化为 1-bit 游程缓存，同一像素矩形例程绘制；像素游程缓存加速 |
| 二维裁剪 | Cohen–Sutherland（光束越界到网格、网格线、测试）、Liang–Barsky（传送门光芒裁到安全视口）、Sutherland–Hodgman（多边形裁剪） |
| 形体表示 | 长方体、正 n 棱柱（八棱带凹槽立柱）、正二十面体（黄金比例顶点 → 20 个外法向三角面 / 30 条棱） |
| 图形变换 | 3×3：平移、旋转、缩放、错切、对称；4×4：绕 X/Y/Z 旋转、平移、缩放、欧拉角 `Rz(yaw)·Rx(pitch)·Ry(roll)`、方向向量变换 |
| 三维显示 | 等距正交投影、背面剔除、Lambert 漫反射、画家算法深度排序、线框/幽灵叠加、径向光晕（numpy 掩码混合） |

## 画风与叙事

- **画风**：在原有等距暖色石室上做了一轮统一升级——窗外是紫橙渐变的黄昏海面（星点、落日、海面波光与金色倒影），四壁挂起会轻微呼吸闪烁的玻璃壁灯，墙裙与腰线、灰泥颗粒、檐口阴影、地板暖光与传送门冷光的光池、窗光柱里缓缓漂浮的微尘，以及一层压暗四角的暗角。面板与按钮改为竖向渐变 + 顶部高光 + 内描边 + 投影；全部仍由手写图元逐像素画出。
- **序章《第七层》**（4 页）：雾港灯塔第七层、外公的守灯人岁月 → 船少了、灯暗了，外公留下那句“光不会自己找到路，它得有人记得，它该往哪里去” → 多年后你推开第七层的门，一切停在那个黄昏 → 校准核心是“让心回到它本来的方向”，引光入器是“让光抵达它该去的地方”，两印齐亮，门就醒了。
- **尾声《走进清晨》**（3 页）：传送门亮起 → 门框内侧露出你小时候歪歪扭扭的刻字，和有人用很轻的刻痕补上的回答 → 你走进清晨，第七层的灯一直亮着；你没有修好一盏灯，只是带着被照亮过的自己，成了光。
- **通关总结页《灯还亮着》**：数据卡片上方写着“灯会旧，镜会偏，但只要有人愿意把光重新摆正，清晨就会如约而来。被爱照亮过的人，也可以成为光。”
- 七幅插画（灯塔、书桌来信、停在黄昏里的密室、两印示意、苏醒的传送门、门框刻字、清晨灯塔）全部由直线、圆、椭圆、扫描线填充、裁剪与渐变在帧缓冲里直接绘制，没有任何图片素材。

## 测试与验证

```
Ran 51 tests — OK
OpenGL 3.3 Core | GLSL 3.30
glGetError=0  readback=1280x800
```

- `tests/test_raster.py`：Bresenham 端点/计数/对称性、线宽、两种直线裁剪一致性、Sutherland–Hodgman 面积、中点圆/椭圆、圆盘面积、凹多边形填充、渐变与 alpha、2D/3D 矩阵、二十面体拓扑、背面剔除、字库。
- `tests/test_gameplay.py`：只通过 `on_mouse_down / on_key / update` 公共输入驱动完整流程（标题 → 序章翻页 → 点击物体 → 按键解谜 → 锁定 → 弹窗自动关闭 → 传送门充能 → 尾声翻页 → 通关总结 → 再玩一次）；序章/尾声跳过、点击跳过按钮、故事数据完整性与全字号中文字形覆盖；8 种镜面组合枚举；按键锁定与释放事件；各界面渲染耗时（平均远低于 33 ms）。
- `tests/test_font.py`：拉丁字宽与原公式逐项一致、中文点阵非空、混排宽度、对齐、阴影、字号规则。
- `python main.py --gl-test`：真实 OpenGL 窗口（隐藏）渲染一帧并回读，校验 `glGetError==0` 且画面非空。

## 说明

- 拉丁字符完全来自手写点阵 ROM；中文字形在首次使用时从系统黑体/雅黑二值化为点阵缓存（`prism/font.py`），不参与任何布局计算之外的渲染。
- 界面已全部汉化，详见 `docs/玩法介绍.md` 第八节。
- 序章/尾声每页的静态层（底图、卡片、插画、标题）只光栅化一次并缓存，翻页后只有打字机正文、光标与按钮走动态层；一页的首次合成约 140–230 ms，之后每帧约 5–6 ms。
