# overleaf-browser for Codex

通过 Codex 桌面版内置浏览器在后台编辑 Overleaf，使用本机 Git 保留每次任务的 diff。无需 VS Code、付费 Git 或额外的账号授权。这个独立项目与 Overleaf 无隶属关系。

## 安装与使用

需要带内置浏览器工具的 Codex、Python 3.9+ 和 Git。复制整个 `skills/overleaf-browser` 文件夹到个人 skills 目录，例如 `~/.codex/skills/overleaf-browser`。新会话中使用 `$overleaf-browser`，提供普通项目网址。首次在内置浏览器登录有相应权限的账号。无需公开项目或分享 Cookie。

- `$overleaf-browser 润色这个项目的摘要` 会直接更新远端。合作者可能陆续看到修改。
- `$overleaf-browser 改写摘要，先给我看` 只生成本地草稿。
- `$overleaf-browser 把指定图片上传到 figures/，添加图注并检查编译` 会先核对上传，再改引用。

浏览器操作由 Codex 执行。脚本只在本机对比文件，不能独立连接 Overleaf。每个任务目录的 `changes.patch` 汇总计划改动，每步的 `record.json` 区分草稿、待核验、已匹配和不匹配。二进制文件可查看前后副本。片段的行号相对于片段，不能直接把整个补丁应用到项目。记录包含论文原文，请勿公开。

网页可能只显示当前片段，选区检查和提交也不是原子操作。工具无法锁定其他作者，无法备份或恢复批注、修订和 History。文件列表只能证明上传项存在。脚本的 matched 表示提供的回读数据与计划内容一致，依赖 Codex 取得真实回读数据。

按段写入，同一文件完成后统一确认远端保存。成功时只报摘要和 diff 路径。批量记录和核验、草稿及中断恢复见[本地记录说明](skills/overleaf-browser/references/journal.md)。

## English quick start

Copy `skills/overleaf-browser` into your personal skills directory. Use Codex Desktop with built-in browser control, Python 3.9+ and Git. Example request — “Use $overleaf-browser to revise the abstract at my project URL.” Edits go live by default. Say “draft only” to keep changes local. Reviews are read-only. Sign in yourself in the built-in browser.

The helper is offline. Keep one private task directory per task and one writer per directory. Snapshots contain manuscript text. The aggregate patch includes planned edits and may contain excerpts. Check per-step verification status before reusing a change. No automatic rollback or guarantee of conflict-free collaboration.

## Tests

Run `python -B -m unittest discover -s tests` from the repository root. Synthetic tests exercise the local journal only.
