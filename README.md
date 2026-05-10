# NeckGuard

NeckGuard 是一个面向 Windows 日常使用的双摄肩颈姿势提醒工具。

当前版本不是单纯的“关键点演示”，而是一个托盘常驻的桌面应用：

- 同时使用前视和侧视摄像头
- 先做一次端正姿势标定
- 持续监测肩颈相关偏姿
- 在接近阈值时给出中文调整建议
- 在持续超阈值时发出托盘提醒和提示音

## 当前定位

这个仓库当前更接近 `daily-use desktop app`，不是最初的 `pose monitor MVP`。

主入口已经切换为：

- `app.py`：单实例启动入口
- `runtime/`：托盘、预览、监测状态机、设置窗口
- `vision/posture_monitor.py`：Pose + Face 融合分析
- `camera/capture.py`：双摄采集与后端回退
- `utils/`：设置、日志、路径、Windows 集成

## 主要功能

- 双摄在线检查与自动重连
- 手动标定端正姿势
- 前视 / 侧视专用点位与姿态指标
- 中文教练式预览 UI
- 中文动作建议
- 报警触发时间可调
- 托盘常驻、全局快捷键、开机启动
- Windows one-folder 打包

## 项目结构

```text
Neck-Guard/
├─ app.py
├─ requirements.txt
├─ build_windows.ps1
├─ camera/
│  └─ capture.py
├─ runtime/
│  ├─ app_controller.py
│  ├─ monitoring_session.py
│  ├─ preview_renderer.py
│  ├─ settings_window.py
│  ├─ tray_controller.py
│  └─ guidance.py
├─ utils/
│  ├─ app_paths.py
│  ├─ logging_setup.py
│  ├─ settings_store.py
│  ├─ single_instance.py
│  ├─ windows_integration.py
│  ├─ windows_ui.py
│  └─ config/
└─ vision/
   └─ posture_monitor.py
```

## 运行环境

- Windows 11 优先
- Python 3.12 推荐
- 两路可用摄像头

## 本地运行

1. 创建虚拟环境

```powershell
python -m venv .venv
```

2. 激活

```powershell
.\.venv\Scripts\Activate.ps1
```

3. 安装依赖

```powershell
pip install -r requirements.txt
```

4. 启动

```powershell
python app.py
```

如果你不想激活环境，也可以直接运行：

```powershell
.\.venv\Scripts\python.exe app.py
```

## 打包

Windows 打包脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

输出目录：

```text
dist/NeckGuard/
```

## 使用说明

- 启动后默认进入托盘
- 托盘菜单可以开始标定、暂停监测、显示预览、打开提醒设置
- 默认正式报警时间为 `3.0` 秒
- 预览窗口底部会优先显示“怎么调”的中文指导

## 本地配置与数据

- 设置文件：`%APPDATA%\NeckGuard\settings.json`
- 日志目录：`%LOCALAPPDATA%\NeckGuard\logs`
- 模型缓存：`%LOCALAPPDATA%\NeckGuard\models`

姿势基线只保存在当前进程内存里，重启后需要重新标定。

## 分支建议

当前仓库已经从最初 MVP 演进为大改版本，所以推荐这样管理：

- `main`
  - 只保留可直接运行、文档同步、已做基本打包验证的版本
- `feat/*`
  - 承载 UI、提醒逻辑、算法调整、托盘交互等较大改动
- `fix/*`
  - 用于修单点 bug
- `chore/*`
  - 用于构建、依赖、文档和仓库整理

## 现在是否适合直接推 main

如果只是“功能已经能跑”，还不够直接推 `main`。

更合理的流程是：

1. 先把当前版本作为 `feat/*` 分支推上去
2. 做一次完整自测
3. 确认 README / CONTRIBUTING / 打包链路一致
4. 再合并回 `main`

也就是说，这个版本已经适合做 `feature branch` 推送；是否直接进 `main`，取决于你是否把它视为“当前稳定主线”。
