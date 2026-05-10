# NeckGuard

NeckGuard 是一个轻量级桌面姿态监测原型，使用笔记本前置摄像头进行实时上半身姿态检测，并在画面中叠加骨架关键点。

## 功能概览

- Python 实现
- OpenCV 采集摄像头画面
- MediaPipe Pose 实时推理
- 实时绘制姿态骨架
- 按 `q` 退出

## 项目结构

```text
NeckGuard/
├─ app.py
├─ requirements.txt
├─ camera/
│  ├─ __init__.py
│  └─ capture.py
├─ vision/
│  ├─ __init__.py
│  └─ pose_detector.py
└─ utils/
   ├─ __init__.py
   └─ config/
      └─ __init__.py
```

## 环境要求

- Windows / macOS / Linux
- Python 3.11+
- 可用摄像头设备

## 安装与运行

1. 创建虚拟环境

```bash
python -m venv .venv
```

2. 激活虚拟环境

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
source .venv/bin/activate
```

3. 安装依赖

```bash
pip install -r requirements.txt
```

4. 运行程序

```bash
python app.py
```

如果你的终端中 `python` 还不可用，可直接使用：

```powershell
.\.venv\Scripts\python.exe app.py
```

## 使用说明

- 启动后会打开窗口 `NeckGuard`
- 画面中检测到人体时会显示姿态关键点与连线
- 按 `q` 退出程序

## 注意事项

- 默认摄像头索引是 `0`，如需切换设备可修改 `app.py` 中 `CameraCapture(camera_index=0)`。
- 在部分 MediaPipe 发行形态下，首次运行会自动下载 Pose 模型文件到 `utils/config/`（已通过 `.gitignore` 忽略，不会进入版本库）。

## Git 协作规范（简版）

- 默认分支：`main`
- 功能分支：`feat/*`
- 修复分支：`fix/*`
- 维护分支：`chore/*`
- 提交格式：`type(scope): summary`

详细协作流程见 `CONTRIBUTING.md`。
