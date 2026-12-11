<p align="center"><img src="nono/web/icon.svg" width="88" alt="NONO"></p>

<h1 align="center">NONO</h1>

<p align="center"><b>本地优先的个人助理工作台。</b><br>
按你的风格对话，背后接着知识库、长期记忆、后台智能体、自我优化和用量看板——全部跑在你自己的电脑上。</p>

<p align="center"><a href="README.md">English</a> · <a href="#安装">安装</a> · <a href="#它是怎么工作的">原理</a></p>

<p align="center"><img src="docs/zh/chat.png" width="860" alt="对话"></p>

## 为什么是 NONO

- **一句话就够。** 你只管说，答复、记住、查笔记还是派给智能体，由 NONO 自己判断，不用选模式。
- **大脑随便换。** OpenAI、Claude、DeepSeek、OpenRouter、本地 Ollama，或任何 OpenAI 兼容接口，随时切换。
- **数据留在家里。** 对话、记忆、知识索引都在一个文件夹（`~/.nono`）里，除了你选的模型，不发往任何地方。
- **零依赖。** 只用 Python 标准库加一个免构建的网页界面，几秒装好，macOS、Linux、Windows 都能跑。
- **先用演示模式。** 不填 Key 也能先逛一圈，新手引导一步步带你接好模型。

## 能力

| | |
|---|---|
| 💬 **对话与风格** | 流式对话、Markdown 渲染。语气可选简洁 / 亲切 / 老师 / 专业，可给助理起名、写常驻要求。 |
| 📚 **知识库** | 拖入文件或指定文件夹（Markdown、文本、代码、网页……），增量全文索引，支持中文；相关内容自动带入回答。 |
| 🧠 **记忆** | 你提到的长期事实和偏好会被记住，每一条都能查看、编辑、置顶、删除。 |
| ⚡ **智能体** | 大活在后台交给 **Claude Code、Codex、Gemini CLI、opencode**（自动发现）或你自定义的命令；一个都没装就由模型自己做。结果回到对话里。 |
| 🌱 **自我优化** | 每条回答都能 👍 / 👎；你的纠正会变成一条待采纳的「经验」，采纳后影响之后的每次回答；「复盘」把近期反馈提炼成新经验。 |
| 📊 **数据看板** | 每日消息与 Token、任务成功率、满意度、模型和智能体用量。 |
| 📱 **App** | macOS 原生 App、手机和电脑都能安装的 PWA，或者直接用浏览器。 |

<p align="center">
  <img src="docs/zh/onboarding.png" width="420" alt="新手引导">
  <img src="docs/zh/dashboard.png" width="420" alt="看板">
</p>
<p align="center">
  <img src="docs/zh/memory.png" width="420" alt="记忆与经验">
  <img src="docs/zh/mobile.png" width="200" alt="手机">
</p>

## 安装

**macOS App**：在 [Releases](https://github.com/nfau59/nono/releases) 下载 `NONO-macOS.zip`，解压后把 `NONO.app` 拖进「应用程序」。第一次打开请右键 →「打开」（App 未公证）。需要 Python 3.9+（`brew install python` 或 [python.org](https://www.python.org/downloads/)）。

**任意系统一行安装：**

```sh
curl -fsSL https://raw.githubusercontent.com/nfau59/nono/main/install.sh | sh
nono
```

**用 pip / pipx / uv：**

```sh
pipx install git+https://github.com/nfau59/nono     # 或 uv tool install git+https://github.com/nfau59/nono
nono
```

**从源码：** `git clone https://github.com/nfau59/nono && cd nono && python3 -m nono`

启动后自动打开 <http://127.0.0.1:8130> 并进入新手引导。

### 在手机上用

```sh
nono --host 0.0.0.0
```

在手机上打开它打印的链接（同一 Wi-Fi 或 [Tailscale](https://tailscale.com)），再「添加到主屏幕」。从其他设备访问一律需要链接里的访问令牌。

## 它是怎么工作的

```mermaid
flowchart LR
  U([你]) -->|一句话| C[对话循环]
  C --> P[人设与风格]
  C --> M[(记忆)]
  C --> L[(已采纳经验)]
  C --> K[(知识索引)]
  C <-->|流式 + 工具| B{{模型<br>OpenAI · Claude · DeepSeek · Ollama · …}}
  B -- remember --> M
  B -- search_knowledge --> K
  B -- delegate_task --> A[智能体执行<br>Claude Code · Codex · Gemini · 自定义 · 模型]
  A -->|结果| C
  U -->|👍 / 👎| R[复盘] -->|提议| L
  C & A --> D[看板]
```

每条消息都会用人设、语气、相关记忆、已采纳经验和匹配的笔记拼出系统提示；模型流式作答，并可调用 `remember`、`search_knowledge`、`delegate_task` 三个工具。派出的任务在工作文件夹（`~/nono-workspace`）里作为后台进程运行，完成后把结果发回原对话。

数据全部在 `~/.nono`（可用 `NONO_HOME` 或 `--data` 改）：`config.json` 设置（权限 600，API Key 只发给你选的模型服务商）、`nono.db` 对话/记忆/任务/经验/用量、`knowledge/` 拖进来的文件、`tasks/` 智能体日志。整个文件夹拷走就是备份，删掉就是重新开始。

**安全**：默认只监听 `127.0.0.1`；外部访问要令牌；来源不符或可疑 Host（DNS 重绑定）的请求一律拒绝。智能体会在你的电脑上真实执行命令，可在「设置 → 智能体」里给每个智能体加权限参数。

## 定制

- **任意 OpenAI 兼容服务**（vLLM、LM Studio、llama.cpp、LiteLLM……）：选「自定义」填接口地址。
- **你自己的智能体**：「设置 → 智能体 → 自定义智能体」，例如 `aider --message {prompt}`。
- `nono doctor` 一键检查 Python、模型连接和已安装的智能体。

## 开发

```sh
python3 -m unittest discover -s tests -v    # 无需任何依赖
python3 -m nono --data /tmp/nono-dev         # 用临时数据目录
sh app/macos/build.sh                        # 构建 NONO.app（需要 Xcode 命令行工具）
```

## 许可证

[Apache-2.0](LICENSE)
