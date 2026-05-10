# Contributing Guide

这个仓库已经不再是最初的单文件姿态检测原型，而是一个 Windows 托盘常驻应用。协作时请以“可运行、可打包、可维护”为第一优先级。

## 分支策略

- `main`
  - 只保留当前稳定主线
  - 必须满足：可启动、文档同步、至少做过一次本地打包或运行验证
- `feat/*`
  - 新功能、大改 UI、提醒逻辑、状态机、分析链路调整
- `fix/*`
  - 明确 bug 修复
- `chore/*`
  - 构建、依赖、仓库整理、文档维护

推荐流程：

1. 拉取最新主线

```bash
git pull --rebase origin main
```

2. 从主线切分支

```bash
git switch -c feat/<topic>
```

3. 本地验证

至少完成以下其中一项：

- `python app.py`
- `python -m py_compile ...`
- `powershell -ExecutionPolicy Bypass -File .\build_windows.ps1`

4. 小步提交

提交信息格式：

```text
type(scope): summary
```

例如：

```text
feat(runtime): add tray-based coaching preview
fix(capture): improve dual-camera backend fallback
docs(readme): update app architecture and usage
```

5. 推送分支并发起 PR

## 提交前检查

推送到 `main` 前，请至少确认：

- 应用能正常启动
- 双摄状态机没有明显回归
- README 与当前真实结构一致
- 打包脚本没有失效
- 没有把 `dist/`、`build/`、`.venv/` 这类生成物带进提交

## 文档要求

以下变更必须同步更新文档：

- 入口方式变化
- 打包方式变化
- 配置文件位置变化
- 主要交互方式变化
- 分支策略变化

优先更新：

- `README.md`
- `CONTRIBUTING.md`

## 代码约定

- 保持 Windows 桌面场景优先
- 尽量避免把 UI、状态机、姿态分析耦合在一个文件
- 新增用户可见行为时，优先给出中文提示
- 保持生成物与源码分离

## 不应提交的内容

- `dist/`
- `build/`
- `.venv/`
- 日志文件
- 本地缓存模型
- 自动生成的 `.spec` 文件

## 合并到 main 的建议门槛

当前仓库更适合采用“先 feature、后 main”的方式：

1. 新功能先进入 `feat/*`
2. 完成自测与文档同步
3. 再合并到 `main`

如果一个版本还需要你额外解释“现在入口在哪、旧文件还用不用、怎么打包”，那它通常还不应该直接进 `main`。
