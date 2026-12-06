---
type: reference
tags: []
sources:
  - 本机 claude --help 输出（Claude Code 2.1.335）
batch: 直出
---

# Claude Code 命令速查

## 第一部分 常用

### 1. 起会话

```bash
claude                          # 交互式，当前目录
claude "帮我看看这个报错"        # 带任务启动
claude -c                       # 继续当前目录最近一次会话
claude -r                       # 从列表挑一个恢复
claude -r "登录重构"            # 按名字/ID 恢复
claude --fork-session -r <id>   # 恢复但开新会话，原会话不动
claude -n "支付模块重构"        # 给会话起名
claude --add-dir ../backend     # 额外授权一个目录
```
%%
@AI
登录重构是指什么，恢复是指恢复什么
额外授权目录是指什么
%%
### 2. 模型与成本

```bash
claude --model sonnet           # 本机 = deepseek-v4-pro
claude --model haiku            # 本机 = deepseek-v4.1-flash
claude --model deepseek-v4-pro  # 直接写网关模型名
claude --fallback-model haiku   # 主模型忙时降级
claude -p "..." --max-budget-usd 0.5   # 单次任务花费上限
```

### 3. 权限

五种模式：`plan`（只读规划）、`acceptEdits`（自动改文件，命令仍确认）、`auto`、`dontAsk`、`bypassPermissions`（全放行）。

```bash
claude --permission-mode plan
claude --permission-mode acceptEdits
claude --allowedTools "Bash(git *) Edit Read"    # 白名单
claude --disallowedTools "Bash(rm *)"            # 黑名单
claude --dangerously-skip-permissions
```

### 4. 无人值守 / 脚本

```bash
claude -p "跑测试并修掉失败用例"
claude -p "..." --output-format json            # 结构化结果：is_error / num_turns / cost
claude -p "..." --output-format stream-json --verbose
claude -p "..." --json-schema '{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"]}'
echo "这个函数干嘛的" | claude -p
claude -p "..." --no-session-persistence        # 不留痕迹
```

### 5. 后台与并行

```bash
claude --bg "定义订单领域模型"   # 后台起一个，立即返回 id
claude agents                   # 列后台会话
claude logs <id>                # 看输出
claude attach <id>              # 接管到当前终端
claude stop <id>                # 停（对话保留）
claude respawn <id>             # 新版本重启
claude rm <id>                  # 清掉（连带 worktree）
claude -w feat-login            # 为会话创建 git worktree
claude -w feat-login --tmux     # 再配 tmux 窗格
claude --bg -w feat-a "实现 A"  # 最小团队：一人一 worktree 一后台会话
```

### 6. 配置与排查

```bash
claude doctor                   # 体检：配置、网络、API 连通
claude update                   # 升级
claude mcp list                 # 已接 MCP
claude plugin list              # 插件清单
claude auth                     # 登录态
claude --settings <文件或JSON>  # 临时覆盖配置
claude --safe-mode              # 关掉所有自定义
claude --bare                   # 极简：不读 CLAUDE.md、不同步插件
claude --restricted             # 受限：禁 Bash/联网，文件限工作目录
claude --debug / --debug=hooks,mcp
```

### 7. 会话内斜杠命令（常用）

| 命令 | 作用 |
|---|---|
| `/status` | 当前模型、端点、账号 |
| `/model` | 切模型档位 |
| `/config` | 图形化设置 |
| `/permissions` | 权限规则 |
| `/context` | 上下文占用 |
| `/compact` | 手动压缩 |
| `/clear` | 清空重开 |
| `/cost` | 本次花费 |
| `/rewind` | 回退检查点 |
| `/init` | 生成 CLAUDE.md |
| `/memory` | 记忆文件 |
| `/agents` | 子代理 |
| `/mcp` `/plugin` | 服务与插件 |
| `/export` | 导出对话 |

## 第二部分 全部命令行

### A. CLI 参数（全量）

"仅 -p" 表示该参数只在 `--print` 模式有效。

| 参数 | 说明 |
|---|---|
| `--add-dir <dirs...>` | 追加可访问目录 |
| `--agent <agent>` | 指定当前会话的 agent，覆盖 settings 里的 agent |
| `--agents <json-or-file>` | 内联 JSON 或文件定义自定义 agent（`-p` 下传文件路径） |
| `--allow-dangerously-skip-permissions` | 把"跳过权限"变成可选，但不默认开启 |
| `--allowedTools, --allowed-tools` | 允许的工具列表，逗号或空格分隔 |
| `--append-system-prompt` | 在默认系统提示末尾追加文本 |
| `--autocompact <auto\|tokens>` | 自动压缩阈值，不小于 100k |
| `--ax-screen-reader` | 屏幕阅读器友好输出（纯文本、无边框动画） |
| `--bg, --background` | 后台启动，立即返回 id（配合 `--resume` 可续跑） |
| `--bare` | 极简模式：跳过 hooks、LSP、插件同步、CLAUDE.md 等 |
| `--betas` | 附加 beta 请求头（仅 API key 用户） |
| `--brief` | 开启 SendUserMessage 工具，让 Claude 主动给你发消息 |
| `--chrome` | 开启 Claude in Chrome |
| `--cloud [desc\|id\|url]` | 创建云端会话或接管已有会话 |
| `-c, --continue` | 继续当前目录最近一次对话 |
| `--dangerously-skip-permissions` | 跳过全部权限检查 |
| `-d, --debug [filter]` | 调试模式，可过滤分类，如 `--debug=hooks,mcp` |
| `--debug-file <path>` | 调试日志写文件（隐含开启 debug） |
| `--desktop` | 改为在桌面版打开（可配合 `-r` 选会话） |
| `--disable-slash-commands` | 禁用全部技能与斜杠命令 |
| `--disallowedTools, --disallowed-tools` | 拒绝的工具列表 |
| `--effort <level>` | 推理强度：low / medium / high / xhigh / max |
| `--environment <id>` | 在指定自托管环境创建云端会话 |
| `--exclude-dynamic-system-prompt-sections` | 把 cwd、env、git 状态等挪到首条用户消息，提高跨用户缓存命中 |
| `--fallback-model <model>` | 主模型忙时按序降级的模型，逗号分隔 |
| `--file <file_id:path...>` | 启动时下载文件到相对路径 |
| `--fork-session` | 恢复时新建会话 ID 而非复用（配合 `-r`/`-c`） |
| `--forward-subagent-text` | 转发子代理文本与思考块（仅 `-p` + stream-json） |
| `--from-pr [number\|url]` | 恢复与某个 PR 关联的会话 |
| `-h, --help` | 帮助 |
| `--ide` | 启动时自动连接唯一可用 IDE |
| `--include-hook-events` | 输出流含 hook 生命周期事件（仅 stream-json） |
| `--include-partial-messages` | 输出流含增量消息块（仅 `-p` + stream-json） |
| `--input-format <text\|stream-json>` | 输入格式（仅 `-p`） |
| `--json-schema <schema>` | 结构化输出校验（仅 `-p`） |
| `--max-budget-usd <amount>` | API 调用花费上限（仅 `-p`） |
| `--mcp-config <configs...>` | 从 JSON 文件或字符串加载 MCP |
| `--model <model>` | 模型，可用别名 fable / opus / sonnet 或全名 |
| `-n, --name <name>` | 会话显示名（提示框、resume 列表、终端标题） |
| `--no-chrome` | 关闭 Claude in Chrome |
| `--no-session-persistence` | 不落盘、不可恢复（仅 `-p`） |
| `--output-format <text\|json\|stream-json>` | 输出格式（仅 `-p`） |
| `--permission-mode <mode>` | acceptEdits / auto / bypassPermissions / manual / dontAsk / plan |
| `--permission-prompts <host\|none>` | `-p` 下权限提示由谁回答，none 即一律拒绝 |
| `--plugin-dir <path>` | 临时加载插件目录或 zip，可重复 |
| `--plugin-url <url>` | 临时从 URL 拉插件 zip，可重复 |
| `-p, --print` | 打印结果后退出（非交互，可接管道） |
| `--prompt-suggestions [value]` | 每轮后给下一条建议提示 |
| `--remote-control [name]` | 交互会话开启远程控制 |
| `--remote-control-session-name-prefix` | 远程控制会话名前缀，默认主机名 |
| `--replay-user-messages` | 把 stdin 的用户消息回显到 stdout（stream-json 双向） |
| `--restricted` | 受限模式：移除 Bash/PowerShell/WebFetch 等，忽略用户与项目设置 |
| `-r, --resume [value]` | 按 ID 或名字恢复，或从列表挑 |
| `--safe-mode` | 关闭全部自定义（CLAUDE.md、技能、插件、hooks、MCP、主题等） |
| `--session-id <uuid>` | 指定会话 ID，必须是合法 UUID |
| `--setting-sources <sources>` | 只加载 user / project / local 中指定来源 |
| `--settings <file-or-json>` | 额外加载设置文件或 JSON 串 |
| `--strict-mcp-config` | 只用 `--mcp-config` 的 MCP，忽略其他配置 |
| `--system-prompt <prompt>` | 替换系统提示 |
| `--system-prompt-snapshot <on\|off>` | 系统提示记录一次后复用（on，默认），off 则每次重渲染 |
| `--teleport [session]` | 恢复 teleport 会话 |
| `--tmux` | 为 worktree 建 tmux 会话（需 `--worktree`） |
| `--tools <tools...>` | 内置工具集：`""` 无、`default` 默认、或 `Bash,Edit,Read` |
| `--verbose` | 覆盖 verbose 设置 |
| `-v, --version` | 版本号 |
| `-w, --worktree [name]` | 为会话创建 git worktree |

### B. 子命令（全量）

| 子命令 | 作用 |
|---|---|
| `agents [options]` | 管理后台 agent |
| `attach <id\|name>` | 把后台会话接管到当前终端 |
| `auth` | 管理认证 |
| `auto-mode` | 查看或重置 auto 模式配置 |
| `doctor` | 安装体检 |
| `gateway [options]` | 运行企业认证/遥测网关 |
| `import [options] [source]` | 从其他 AI 编码工具导入配置 |
| `install [target]` | 安装原生构建，target 可选 stable / latest / 版本号 |
| `logs <id\|name>` | 打印后台会话近期输出 |
| `mcp` | 配置与管理 MCP 服务 |
| `plugin`, `plugins` | 管理插件 |
| `purge [options] [path]` | 删除某项目的 Claude Code 数据（仅本机） |
| `respawn [options] [id]` | 用当前版本重启后台会话，`--all` 全重启 |
| `rm <id>` | 安全移除后台会话并删 worktree（对话保留） |
| `setup-token` | 配置长期认证 token（需订阅） |
| `stop`, `kill <id>` | 停止后台会话（对话保留） |
| `ultrareview [options] [target]` | 云端多 agent 代码审查当前分支或 PR |
| `update`, `upgrade` | 检查并安装更新 |

### C. 斜杠命令

本机内置集（随版本与已装插件、技能变化，输入 `/` 可看全部）：

| 组 | 命令 |
|---|---|
| 会话 | `/clear` `/compact` `/resume` `/rewind` `/export` `/exit` `/quit` |
| 模型与成本 | `/model` `/cost` `/usage` `/status` |
| 上下文 | `/context` `/memory` `/init` |
| 配置 | `/config` `/permissions` `/hooks` `/output-style` `/theme` `/vim` `/terminal-setup` |
| 协作 | `/agents` `/mcp` `/plugin` `/skills` `/plan` `/btw` |
| 诊断 | `/doctor` `/bug` `/feedback` `/release-notes` |

已装插件（superpowers、obsidian、obsidian-sync）会额外注册各自的命令与技能，以 `/` 菜单实际显示为准。

### D. 环境变量（已验证）

| 变量 | 作用 |
|---|---|
| `ANTHROPIC_BASE_URL` | API 端点，本机 `https://maas.qianwenaiapi.com/apps/anthropic` |
| `ANTHROPIC_AUTH_TOKEN` | 鉴权 token，本机读 `QWEN_TOKEN_PLAN_CN_API_KEY` |
| `ANTHROPIC_MODEL` | 默认模型 |
| `ANTHROPIC_DEFAULT_OPUS_MODEL` 等 | 各档位别名指向的模型 |
| `ANTHROPIC_SMALL_FAST_MODEL` | 小任务模型 |
| `CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT` | 关闭未知模型上下文窗口限制 |
| `CLAUDE_CODE_ATTRIBUTION_HEADER` | 归属请求头开关 |
| `CLAUDE_CODE_SIMPLE` | 由 `--bare` 置 1 |
| `CLAUDE_CODE_SAFE_MODE` | 由 `--safe-mode` 置 1 |