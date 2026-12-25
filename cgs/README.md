# cgs 目录说明

本目录与项目源码目录 `src/` 同级（均位于仓库根目录）。

- **游戏全部源码**：[`../src/`](../src/)（入口 `src/main.py`，源码包 `src/prism/`）。
- **详细技术说明**：[`src/README.md`](../src/README.md)。
- **玩法文档与截图**：[`src/docs/玩法介绍.md`](../src/docs/玩法介绍.md)、`src/docs/screenshots/`。

本地若将依赖（`glfw`、`PyOpenGL`）放在同级 `cgs/extend/` 下，双击 `src/play.bat` 会自动把它加入 `PYTHONPATH`，无需额外安装。
