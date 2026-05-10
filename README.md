# NeckGuard

本仓库已初始化为可长期维护的 Git 项目，默认分支为 `main`，并包含基础协作规范。

## 快速开始

1. 查看状态
   - `git status`
2. 新建功能分支
   - `git switch -c feat/<short-topic>`
3. 提交变更
   - `git add .`
   - `git commit`
4. 合并到 `main`（推荐通过 PR）

## 提交规范

建议使用以下格式：

- `feat(scope): ...`
- `fix(scope): ...`
- `docs: ...`
- `refactor: ...`
- `test: ...`
- `chore: ...`

仓库已配置 `commit.template=.gitmessage`，执行 `git commit` 时会自动带出模板。

## 分支规范

- `main`: 稳定分支
- `feat/*`: 新功能
- `fix/*`: 缺陷修复
- `chore/*`: 运维或杂项

## 接入 GitHub

在 GitHub 创建空仓库后执行：

```bash
git remote add origin <your-repo-url>
git push -u origin main
```

后续常用：

```bash
git push
git pull --rebase
```

更多协作细节见 `CONTRIBUTING.md`。

