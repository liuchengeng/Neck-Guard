# Contributing Guide

本项目目标是保持“最小可运行、可维护、可协作”的开发节奏。

## 工作流

1. 拉取主分支最新代码：`git pull --rebase origin main`
2. 创建分支：`git switch -c feat/<topic>` 或 `git switch -c fix/<topic>`
3. 完成功能后进行本地验证
4. 小步提交，保持每次提交语义清晰
5. 推送分支并发起 PR
6. 评审通过后合并

## 提交约定

提交信息格式：`type(scope): summary`

推荐类型：

- `feat` 新功能
- `fix` 缺陷修复
- `docs` 文档改动
- `refactor` 重构
- `test` 测试相关
- `chore` 构建/依赖/杂项维护

示例：`feat(pose): add real-time skeleton overlay`

仓库已配置 `.gitmessage` 作为提交模板，可直接执行 `git commit` 使用。

## 代码与运行要求

- 保持实现简单，不引入 GUI 框架
- 当前版本不使用线程
- 摄像头主循环保持单进程、单循环
- 关键路径变更需附上最少一次本地运行验证结果

## PR 要求

- 说明改动内容与改动动机
- 说明验证方式（命令或步骤）
- 避免把无关改动打包进同一个 PR
- 如变更用户可见行为，更新 `README.md`

## 安全与敏感信息

- 禁止提交密钥、证书、密码、Token
- 使用 `.env.example` 共享配置结构
- 本项目运行时模型文件与缓存应保持在 `.gitignore` 中
