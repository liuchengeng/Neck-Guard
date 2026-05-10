# Contributing Guide

## 工作流

1. 从 `main` 拉最新代码：`git pull --rebase origin main`
2. 新建分支：`git switch -c feat/<topic>`
3. 小步提交，保持每次提交可回滚、可解释
4. 推送分支并创建 PR
5. 审查通过后合并

## Commit 约定

格式：`type(scope): summary`

类型建议：

- `feat`: 新功能
- `fix`: 修复
- `docs`: 文档
- `refactor`: 重构
- `test`: 测试
- `chore`: 杂项维护

示例：`fix(api): handle empty token response`

## PR 基本要求

- 描述改动动机和影响范围
- 列出测试方式或验证步骤
- 避免把无关改动打进同一个 PR

## 安全与敏感信息

- 不要提交密钥、证书、密码
- 使用 `.env.example` 共享配置结构，不提交真实 `.env`

