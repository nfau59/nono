'use strict';
/* NONO web app — no build step, no dependencies. */

// ---------------------------------------------------------------- helpers
const $ = (s, r = document) => r.querySelector(s);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'html') el.innerHTML = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : String(kid));
  return el;
}
async function api(path, opts = {}) {
  const init = { method: opts.method || (opts.body ? 'POST' : 'GET'), headers: {} };
  if (opts.body) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e4 ? (n / 1e3).toFixed(1) + 'k' : String(n ?? 0);
function ago(ts) {
  if (!ts) return '';
  const s = Date.now() / 1000 - ts;
  if (s < 60) return t('justNow');
  if (s < 3600) return t('minAgo', { n: Math.floor(s / 60) });
  if (s < 86400) return t('hourAgo', { n: Math.floor(s / 3600) });
  return new Date(ts * 1000).toLocaleDateString();
}
let toastTimer;
function toast(msg, action, fn) {
  const el = $('#toast');
  el.replaceChildren(msg, action ? h('button', { onclick: () => { el.classList.remove('on'); fn(); } }, action) : '');
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), action ? 6000 : 2600);
}

// ---------------------------------------------------------------- icons
const P = {
  chat: '<path d="M4 5h16v11H9l-5 4z"/>',
  tasks: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3.5 6 1.5 1.5L7.5 5M3.5 12l1.5 1.5L7.5 11M3.5 18l1.5 1.5L7.5 17"/>',
  book: '<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H20v15H5.5A1.5 1.5 0 0 0 4 19.5z"/><path d="M4 19.5A1.5 1.5 0 0 0 5.5 21H20"/>',
  brain: '<path d="M9 4a3 3 0 0 0-3 3v.5A3 3 0 0 0 4 13a3 3 0 0 0 2 4.5A3 3 0 0 0 12 19V5a3 3 0 0 0-3-1z"/><path d="M15 4a3 3 0 0 1 3 3v.5a3 3 0 0 1 2 5.5 3 3 0 0 1-2 4.5A3 3 0 0 1 12 19"/>',
  chart: '<path d="M4 20V4M4 20h16"/><path d="M8 16v-5M12 16V8M16 16v-3"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  send: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="2"/>',
  up: '<path d="M7 10v11H4V10zM7 10l4-8a2.5 2.5 0 0 1 3 2.5V9h5a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 17.6 21H7"/>',
  down: '<path d="M17 14V3h3v11zM17 14l-4 8a2.5 2.5 0 0 1-3-2.5V15H5a2 2 0 0 1-2-2.3l1.4-8A2 2 0 0 1 6.4 3H17"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  pin: '<path d="M12 17v5M8 3h8l-1 6 3 4H6l3-4z"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  heart: '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
  phone: '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
  palette: '<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="7.5" r="1"/><circle cx="16" cy="10" r="1"/>',
};
const icon = (name, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ''}</svg>`;

// ---------------------------------------------------------------- i18n
const I18N = {
  en: {
    chat: 'Chat', tasks: 'Tasks', knowledge: 'Knowledge', memory: 'Memory', dashboard: 'Dashboard', settings: 'Settings',
    newChat: 'New chat', justNow: 'just now', minAgo: '{n} min ago', hourAgo: '{n} h ago',
    hello: 'Hi{name}, what can I do for you?', helloSub: 'Ask anything, or hand me a bigger job — I\'ll decide how to handle it.',
    chips: ['Remember that I prefer short answers that lead with the conclusion', 'Research three note-taking apps for personal use and compare them', 'Search my notes for anything about weekly reports', 'Explain what a vector database is with an everyday analogy'],
    placeholder: 'Message {name}…', send: 'Send', stop: 'Stop', copy: 'Copy', copied: 'Copied', good: 'Good answer', bad: 'Could be better',
    whatWrong: 'What should be better next time?', submit: 'Submit', skip: 'Skip', thanks: 'Thanks — noted.',
    learned: 'Learned a new lesson from that.', review: 'Review', remembered: 'Remembered', delegated: 'Handed to', searched: 'Searched knowledge',
    connectModel: 'Connect a model', modelError: 'The model returned an error', taskDone: 'Task finished', taskFailed: 'Task failed',
    newTask: 'What should the agent do?', start: 'Start', agentAuto: 'Pick automatically', cancel: 'Cancel', retry: 'Run again',
    openChat: 'Open chat', noTasks: 'No tasks yet. Ask in chat for something bigger, or start one here.',
    s_queued: 'Queued', s_running: 'Running', s_done: 'Done', s_failed: 'Failed', s_cancelled: 'Cancelled',
    dropFiles: 'Drop text or Markdown files here, or click to choose', folders: 'Folders', addFolder: 'Add a folder path, e.g. ~/Documents/notes',
    add: 'Add', reindex: 'Re-scan', docs: 'Documents', chunks: 'chunks', searchKnowledge: 'Search your knowledge…', noDocs: 'Nothing indexed yet.',
    uploaded: 'Added {n} file(s)', aboutYou: 'About you', lessons: 'Lessons', addMemory: 'Something I should remember about you…',
    noMemories: 'Nothing yet. Tell me things in chat, or add them here.', adopt: 'Adopt', dismiss: 'Dismiss', reflectNow: 'Reflect on recent feedback',
    noLessons: 'Rate replies with 👍 / 👎 and I\'ll turn your feedback into lessons.', addLesson: 'Add a rule, e.g. Always answer in bullet points',
    proposed: 'Proposed', reflected: '{n} new lesson(s) proposed', nothingNew: 'Nothing new to learn yet',
    k_messages: 'Messages', k_tokens: 'Tokens', k_success: 'Task success', k_satisfaction: 'Satisfaction', k_memories: 'Memories', k_docs: 'Documents', k_lessons: 'Active lessons',
    perDayMessages: 'Messages per day', perDayTokens: 'Tokens per day', modelUsage: 'Model usage', agentsUsage: 'Agents', calls: 'calls', last14: 'Last 14 days',
    model: 'Model', style: 'Style', profile: 'You', agents: 'Agents', access: 'Access & data',
    apiKey: 'API key', baseUrl: 'Base URL', modelName: 'Model', test: 'Test connection', testing: 'Testing…', save: 'Save', saved: 'Saved',
    testOk: 'Connected · {model} · {ms} ms', advanced: 'Advanced', useDemo: 'Switch to demo mode', usingDemo: 'Demo mode — pick a provider above to connect a real model.', modelAuto: 'Leave empty to pick automatically',
    p_demo: 'Demo', p_demo_d: 'Try everything, no key', p_openai: 'OpenAI', p_openai_d: 'GPT models', p_anthropic: 'Claude', p_anthropic_d: 'Anthropic API',
    p_deepseek: 'DeepSeek', p_deepseek_d: 'Great value', p_openrouter: 'OpenRouter', p_openrouter_d: 'Hundreds of models', p_ollama: 'Ollama', p_ollama_d: 'Runs on your computer',
    p_custom: 'Custom', p_custom_d: 'Any OpenAI-compatible API',
    assistantName: 'Assistant name', tone: 'Tone', t_concise: 'Concise', t_concise_d: 'Answer first, no filler', t_friendly: 'Friendly', t_friendly_d: 'Warm and encouraging',
    t_teacher: 'Teacher', t_teacher_d: 'Analogies and examples', t_professional: 'Professional', t_professional_d: 'Structured and precise',
    custom: 'Your instructions', customPh: 'Anything I should always keep in mind', autoMemory: 'Remember useful facts from chats automatically',
    yourName: 'What should I call you?', language: 'Language', lang_auto: 'Follow my messages', lang_zh: '中文', lang_en: 'English',
    detected: 'Found on this computer', notFound: 'Not installed', builtin: 'Built-in (uses your model)', defaultAgent: 'Default agent',
    workdir: 'Working folder', extraArgs: 'Extra arguments', customAgent: 'Custom agent', customAgentName: 'Name', customAgentCmd: 'Command, use {prompt} for the task',
    phone: 'Use it on your phone', phoneHow: 'Start NONO with <code class="k">nono --host 0.0.0.0</code>, then open the link it prints on your phone (same Wi-Fi or Tailscale). Add it to your home screen to use it like an app.',
    dataDir: 'Your data lives in', rerunGuide: 'Run the welcome guide again', version: 'Version',
    ob_welcome: 'Hi, I\'m NONO', ob_welcome_d: 'Your personal assistant workbench. Everything stays on your computer.',
    cap1: 'Chat in your style', cap2: 'Your own knowledge base', cap3: 'Long-term memory', cap4: 'Hands jobs to agents', cap5: 'Learns from feedback', cap6: 'Usage dashboard',
    ob_brain: 'Give me a brain', ob_brain_d: 'Pick where my answers come from. You can change it anytime.',
    ob_style: 'How should I talk?', ob_style_d: 'Pick a tone. Fine-tune it later in Settings.',
    ob_tools: 'Knowledge & agents', ob_tools_d: 'Optional — add notes I can search, and see which agents I can use.',
    ob_done: 'All set', ob_done_d: 'A few things to try first:', ob_tip1: 'Tell me something to remember about you', ob_tip2: 'Ask for a bigger job — I\'ll hand it to an agent', ob_tip3: 'Rate my replies so I get better',
    next: 'Continue', back: 'Back', begin: 'Start chatting', skipDemo: 'Use demo for now', needTest: 'Test the connection first',
  },
  zh: {
    chat: '对话', tasks: '任务', knowledge: '知识', memory: '记忆', dashboard: '看板', settings: '设置',
    newChat: '新对话', justNow: '刚刚', minAgo: '{n} 分钟前', hourAgo: '{n} 小时前',
    hello: '你好{name}，今天想做点什么？', helloSub: '随便问，或者交给我一件大事——怎么处理由我来判断。',
    chips: ['记住 我喜欢简短、先给结论的回答', '帮我调研三款适合个人用的笔记软件并对比', '在我的知识库里找找关于周报的内容', '用一个生活比方解释什么是向量数据库'],
    placeholder: '给 {name} 发消息…', send: '发送', stop: '停止', copy: '复制', copied: '已复制', good: '回答得好', bad: '还可以更好',
    whatWrong: '下次哪里可以更好？', submit: '提交', skip: '跳过', thanks: '收到，谢谢。',
    learned: '从这条反馈里学到了一条经验。', review: '去看看', remembered: '已记住', delegated: '已交给', searched: '查了知识库',
    connectModel: '去连接模型', modelError: '模型返回了错误', taskDone: '任务完成', taskFailed: '任务失败',
    newTask: '要智能体做什么？', start: '开始', agentAuto: '自动选择', cancel: '取消', retry: '再跑一次',
    openChat: '回到对话', noTasks: '还没有任务。在对话里交代一件大事，或者在这里直接开始。',
    s_queued: '排队中', s_running: '进行中', s_done: '完成', s_failed: '失败', s_cancelled: '已取消',
    dropFiles: '把文本或 Markdown 文件拖到这里，或点击选择', folders: '文件夹', addFolder: '添加文件夹路径，如 ~/Documents/笔记',
    add: '添加', reindex: '重新扫描', docs: '文档', chunks: '段', searchKnowledge: '搜索你的知识…', noDocs: '还没有内容。',
    uploaded: '已加入 {n} 个文件', aboutYou: '关于你', lessons: '经验', addMemory: '有什么要我记住的…',
    noMemories: '还没有。在对话里告诉我，或者在这里添加。', adopt: '采纳', dismiss: '忽略', reflectNow: '复盘最近的反馈',
    noLessons: '给回答点 👍 / 👎，我会把你的反馈变成经验。', addLesson: '加一条规则，如：回答一律用要点列出',
    proposed: '待采纳', reflected: '提出了 {n} 条新经验', nothingNew: '暂时没有新的可学',
    k_messages: '消息', k_tokens: 'Token', k_success: '任务成功率', k_satisfaction: '满意度', k_memories: '记忆', k_docs: '知识文档', k_lessons: '生效经验',
    perDayMessages: '每日消息', perDayTokens: '每日 Token', modelUsage: '模型用量', agentsUsage: '智能体', calls: '次', last14: '近 14 天',
    model: '模型', style: '风格', profile: '你', agents: '智能体', access: '访问与数据',
    apiKey: 'API Key', baseUrl: '接口地址', modelName: '模型', test: '测试连接', testing: '测试中…', save: '保存', saved: '已保存',
    testOk: '已连接 · {model} · {ms} ms', advanced: '高级', useDemo: '切换到演示模式', usingDemo: '当前是演示模式——在上面选一家服务商即可接入真实模型。', modelAuto: '留空则自动选择',
    p_demo: '演示', p_demo_d: '不用 Key 先体验', p_openai: 'OpenAI', p_openai_d: 'GPT 系列', p_anthropic: 'Claude', p_anthropic_d: 'Anthropic 接口',
    p_deepseek: 'DeepSeek', p_deepseek_d: '性价比高', p_openrouter: 'OpenRouter', p_openrouter_d: '上百种模型', p_ollama: 'Ollama', p_ollama_d: '在你电脑上运行',
    p_custom: '自定义', p_custom_d: '任意 OpenAI 兼容接口',
    assistantName: '助理名字', tone: '语气', t_concise: '简洁', t_concise_d: '先给结论，不说废话', t_friendly: '亲切', t_friendly_d: '温和、会鼓励人',
    t_teacher: '老师', t_teacher_d: '打比方、举例子', t_professional: '专业', t_professional_d: '结构清楚、严谨',
    custom: '你的要求', customPh: '希望我一直记着的要求', autoMemory: '对话中自动记住有用的信息',
    yourName: '怎么称呼你？', language: '语言', lang_auto: '跟随我的消息', lang_zh: '中文', lang_en: 'English',
    detected: '在这台电脑上找到', notFound: '未安装', builtin: '内置（用你的模型）', defaultAgent: '默认智能体',
    workdir: '工作文件夹', extraArgs: '额外参数', customAgent: '自定义智能体', customAgentName: '名字', customAgentCmd: '命令，用 {prompt} 代表任务',
    phone: '在手机上用', phoneHow: '用 <code class="k">nono --host 0.0.0.0</code> 启动，再在手机上打开它打印的链接（同一 Wi-Fi 或 Tailscale）。添加到主屏幕后就像 App 一样用。',
    dataDir: '你的数据存放在', rerunGuide: '重新运行新手引导', version: '版本',
    ob_welcome: '你好，我是 NONO', ob_welcome_d: '你的私人助理工作台。所有数据都留在你自己的电脑上。',
    cap1: '按你的风格对话', cap2: '你自己的知识库', cap3: '长期记忆', cap4: '把大活派给智能体', cap5: '从反馈中成长', cap6: '用量看板',
    ob_brain: '给我接一个大脑', ob_brain_d: '选我的回答从哪里来，之后随时能换。',
    ob_style: '我该怎么说话？', ob_style_d: '选一种语气，之后可以在设置里细调。',
    ob_tools: '知识与智能体', ob_tools_d: '可跳过——放些我能检索的笔记，看看我能用哪些智能体。',
    ob_done: '准备好了', ob_done_d: '可以先试试这几件事：', ob_tip1: '告诉我一件要记住的事', ob_tip2: '交给我一件大事，我会派给智能体', ob_tip3: '给我的回答打分，我会越来越好',
    next: '继续', back: '返回', begin: '开始对话', skipDemo: '先用演示模式', needTest: '先测试连接',
  },
};
let LANG = 'en';
function setLang(pref) {
  LANG = pref && pref !== 'auto' ? (pref.startsWith('zh') ? 'zh' : 'en') : ((navigator.language || 'en').toLowerCase().startsWith('zh') ? 'zh' : 'en');
  document.documentElement.lang = LANG === 'zh' ? 'zh-CN' : 'en';
}
function t(key, vars) {
  let s = (I18N[LANG] && I18N[LANG][key]) ?? I18N.en[key] ?? key;
  if (vars && typeof s === 'string') for (const [k, v] of Object.entries(vars)) s = s.replaceAll('{' + k + '}', v);
  return s;
}

// ---------------------------------------------------------------- markdown (escape first, then format)
function md(src) {
  const blocks = [];
  let text = esc(src).replace(/```[\w-]*\n?([\s\S]*?)(```|$)/g, (_, code) => { blocks.push(code); return `\u0000${blocks.length - 1}\u0000`; });
  const inline = s => s
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  const out = [];
  let list = null, para = [];
  const flushPara = () => { if (para.length) { out.push('<p>' + inline(para.join('<br>')) + '</p>'); para = []; } };
  const flushList = () => { if (list) { out.push(`<${list.tag}>` + list.items.map(i => '<li>' + inline(i) + '</li>').join('') + `</${list.tag}>`); list = null; } };
  const lines = text.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let m;
    if (/^\u0000\d+\u0000$/.test(line.trim())) { flushPara(); flushList(); out.push(line.trim()); continue; }
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { flushPara(); flushList(); const n = Math.min(m[1].length + 2, 6); out.push(`<h${n}>${inline(m[2])}</h${n}>`); continue; }
    if ((m = line.match(/^\s*[-*+]\s+(.*)/)) || (m = line.match(/^\s*\d+[.)]\s+(.*)/))) {
      const tag = /^\s*\d/.test(line) ? 'ol' : 'ul';
      flushPara();
      if (!list || list.tag !== tag) { flushList(); list = { tag, items: [] }; }
      list.items.push(m[1]); continue;
    }
    if ((m = line.match(/^&gt;\s?(.*)/))) { flushPara(); flushList(); out.push('<blockquote>' + inline(m[1]) + '</blockquote>'); continue; }
    if (/^\s*\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      flushPara(); flushList();
      const cells = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim()));
      let html = '<table><tr>' + cells(line).map(c => `<th>${c}</th>`).join('') + '</tr>';
      i += 2;
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) { html += '<tr>' + cells(lines[i]).map(c => `<td>${c}</td>`).join('') + '</tr>'; i++; }
      i--; out.push(html + '</table>'); continue;
    }
    if (!line.trim()) { flushPara(); flushList(); continue; }
    flushList(); para.push(line);
  }
  flushPara(); flushList();
  return out.join('').replace(/\u0000(\d+)\u0000/g, (_, n) => `<pre><code>${blocks[+n]}</code></pre>`);
}

// ---------------------------------------------------------------- app state
const S = { state: null, convs: [], convId: null, streaming: null, view: 'chat', taskOpen: new Set() };
const NAV = [['chat', 'chat'], ['tasks', 'tasks'], ['knowledge', 'book'], ['memory', 'brain'], ['dashboard', 'chart'], ['settings', 'gear']];
const cfg = () => S.state.config;
const agentName = id => id === 'model' ? t('builtin') : ((S.state.agents.find(a => a.id === id) || {}).name || id);

async function loadState() { S.state = await api('/api/state'); setLang(cfg().user.language); }

function renderNav() {
  const c = S.state.counts;
  const badges = { tasks: c.tasks_running ? [c.tasks_running, 'pulse'] : null, memory: c.lessons_proposed ? [c.lessons_proposed, ''] : null };
  $('#nav').replaceChildren(...NAV.map(([id, ic]) => h('button', {
    class: 'nav-item', 'aria-current': S.view === id ? 'page' : null, onclick: () => go(id === 'chat' && S.convId ? 'chat/' + S.convId : id),
    html: icon(ic) + `<span>${t(id)}</span>` + (badges[id] ? `<span class="badge ${badges[id][1]}">${badges[id][0]}</span>` : ''),
  })));
  renderConvs();
}

function renderConvs() {
  const box = $('#convs');
  if (S.view !== 'chat') { box.replaceChildren(); return; }
  box.replaceChildren(
    h('button', { class: 'btn ghost new-chat', onclick: () => go('chat'), html: icon('plus') + esc(t('newChat')) }),
    ...S.convs.map(c => h('button', { class: 'conv' + (c.id === S.convId ? ' on' : ''), onclick: () => go('chat/' + c.id), title: c.title },
      h('span', {}, c.title || '…'),
      h('span', { class: 'x', title: '×', onclick: async e => {
        e.stopPropagation();
        await api('/api/conversations/' + c.id, { method: 'DELETE' });
        S.convs = S.convs.filter(x => x.id !== c.id);
        if (S.convId === c.id) go('chat'); else renderConvs();
      } }, '×'))));
}
async function loadConvs() { S.convs = await api('/api/conversations'); renderConvs(); }

function go(path) { if (location.hash !== '#/' + path) location.hash = '#/' + path; else route(); }
async function route() {
  const [view, arg] = (location.hash.replace(/^#\/?/, '') || 'chat').split('/');
  S.view = NAV.some(n => n[0] === view) ? view : 'chat';
  if (S.view === 'chat') S.convId = arg ? +arg : null;
  renderNav();
  const main = $('#view');
  main.replaceChildren();
  try { await VIEWS[S.view](main, arg); } catch (e) { main.replaceChildren(h('div', { class: 'page' }, h('p', { class: 'err' }, e.message))); }
}

// ---------------------------------------------------------------- chat
const VIEWS = {};
VIEWS.chat = async (main) => {
  const msgs = h('div', { class: 'msgs-inner' });
  const scroller = h('div', { class: 'msgs' }, msgs);
  const ta = h('textarea', { rows: 1, placeholder: t('placeholder', { name: cfg().assistant.name || 'NONO' }), 'aria-label': t('send') });
  const btn = h('button', { class: 'send', 'aria-label': t('send'), disabled: true, html: icon('send') });
  main.replaceChildren(h('div', { class: 'chat' }, scroller, h('div', { class: 'composer' }, h('div', { class: 'composer-inner' }, ta, btn))));
  const fit = () => { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 220) + 'px'; btn.disabled = !ta.value.trim() && !S.streaming; };
  ta.addEventListener('input', fit);
  ta.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } });
  btn.onclick = () => S.streaming ? S.streaming.abort() : submit();
  const submit = () => { const text = ta.value.trim(); if (!text || S.streaming) return; ta.value = ''; fit(); send(text, msgs, scroller, btn); };
  S.chatBox = { msgs, scroller };

  if (S.convId) {
    const data = await api('/api/conversations/' + S.convId).catch(() => null);
    if (!data) return go('chat');
    data.messages.forEach(m => msgs.append(messageEl(m)));
    scroller.scrollTop = scroller.scrollHeight;
  } else {
    const name = cfg().user.name ? (LANG === 'zh' ? '，' : ', ') + cfg().user.name : '';
    msgs.append(h('div', { class: 'hello' },
      h('h1', {}, t('hello', { name })),
      h('p', { class: 'muted' }, t('helloSub')),
      h('div', { class: 'chips' }, t('chips').map((c, i) => h('button', { class: 'chip', style: `animation-delay:${i * 60}ms`, onclick: () => { ta.value = c; fit(); ta.focus(); } }, c)))));
  }
  ta.focus();
};

function toolChip(tool) {
  const map = {
    remember: ['heart', t('remembered') + ' · ' + (tool.text || tool.args?.fact || ''), 'memory'],
    delegate_task: ['bolt', t('delegated') + ' ' + agentName(tool.agent) + ' · #' + tool.task_id, 'tasks'],
    search_knowledge: ['search', t('searched') + (tool.hits ? ' · ' + tool.hits.length : ''), 'knowledge'],
  };
  const [ic, label, target] = map[tool.name] || ['spark', tool.name, null];
  return h('button', { class: 'tool', 'data-go': target, onclick: target ? () => go(target) : null, html: icon(ic) + `<span>${esc(label)}</span>` });
}

function messageEl(m) {
  if (m.role === 'user') return h('div', { class: 'msg user' }, h('div', { class: 'bubble' }, m.content));
  const meta = m.meta || {};
  const wrap = h('div', { class: 'msg assistant' });
  if (meta.task) {
    const st = meta.task.status;
    wrap.append(h('div', { class: 'taskcard' },
      h('header', {}, h('span', { class: 'pill s-' + st, html: '<i></i>' + esc(t('s_' + st)) }), h('span', { class: 'grow' }, meta.task.title)),
      h('div', { class: 'bubble', html: md(m.content) })));
  } else {
    if (meta.tools && meta.tools.length) wrap.append(h('div', { class: 'tools' }, meta.tools.map(toolChip)));
    wrap.append(h('div', { class: 'bubble', html: md(m.content) }));
  }
  if (m.id) wrap.append(actionsEl(m));
  return wrap;
}

function actionsEl(m) {
  const bar = h('div', { class: 'actions' });
  const up = h('button', { class: 'icon-btn' + (m.rating > 0 ? ' on' : ''), title: t('good'), 'aria-label': t('good'), html: icon('up') });
  const down = h('button', { class: 'icon-btn' + (m.rating < 0 ? ' on' : ''), title: t('bad'), 'aria-label': t('bad'), html: icon('down') });
  const copy = h('button', { class: 'icon-btn', title: t('copy'), 'aria-label': t('copy'), html: icon('copy') });
  copy.onclick = () => navigator.clipboard.writeText(m.content).then(() => toast(t('copied')));
  up.onclick = async () => { await api('/api/feedback', { body: { message_id: m.id, rating: 1 } }); up.classList.add('on'); down.classList.remove('on'); toast(t('thanks')); };
  down.onclick = () => {
    if (bar.nextSibling && bar.nextSibling.classList?.contains('fb')) return;
    const input = h('input', { type: 'text', placeholder: t('whatWrong') });
    const box = h('div', { class: 'fb' }, input,
      h('button', { class: 'btn primary', onclick: () => sendFb(input.value) }, t('submit')),
      h('button', { class: 'btn ghost', onclick: () => sendFb('') }, t('skip')));
    const sendFb = async comment => {
      const r = await api('/api/feedback', { body: { message_id: m.id, rating: -1, comment } });
      box.remove(); down.classList.add('on'); up.classList.remove('on');
      if (r.proposed && r.proposed.length) { toast(t('learned'), t('review'), () => go('memory')); refreshCounts(); } else toast(t('thanks'));
    };
    input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) sendFb(input.value); });
    bar.after(box); bar.classList.add('keep'); input.focus();
  };
  bar.append(copy, up, down);
  return bar;
}

async function send(text, msgs, scroller, btn) {
  $('.hello', msgs)?.remove();
  msgs.append(messageEl({ role: 'user', content: text }));
  const wrap = h('div', { class: 'msg assistant' });
  const tools = h('div', { class: 'tools' });
  const bubble = h('div', { class: 'bubble caret' });
  wrap.append(tools, bubble);
  msgs.append(wrap);
  const stick = () => { scroller.scrollTop = scroller.scrollHeight; };
  stick();
  const ctrl = new AbortController();
  S.streaming = ctrl;
  btn.disabled = false; btn.innerHTML = icon('stop'); btn.setAttribute('aria-label', t('stop'));
  let acc = '', frame = 0, doneEv = null;
  const paint = () => { frame = 0; bubble.innerHTML = md(acc); stick(); };
  try {
    const r = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, conversation_id: S.convId }), signal: ctrl.signal });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
        if (!chunk.startsWith('data: ')) continue;
        const ev = JSON.parse(chunk.slice(6));
        if (ev.type === 'start') {
          if (S.convId !== ev.conversation_id) { S.convId = ev.conversation_id; history.replaceState(null, '', '#/chat/' + ev.conversation_id); loadConvs(); }
        } else if (ev.type === 'text') { acc += ev.text; if (!frame) frame = requestAnimationFrame(paint); }
        else if (ev.type === 'tool') { tools.append(toolChip({ name: ev.name, args: ev.args, ...ev.info })); refreshCounts(); stick(); }
        else if (ev.type === 'done') doneEv = ev;
        else if (ev.type === 'error') throw new Error(ev.message);
      }
    }
  } catch (e) {
    if (e.name !== 'AbortError') {
      wrap.append(h('p', { class: 'err small' }, t('modelError') + ': ' + e.message.slice(0, 300), ' ',
        h('a', { href: '#/settings/model' }, t('connectModel'))));
    }
  } finally {
    if (frame) cancelAnimationFrame(frame);
    bubble.classList.remove('caret');
    bubble.innerHTML = md(acc);
    if (!tools.children.length) tools.remove();
    if (doneEv) wrap.append(actionsEl({ id: doneEv.message_id, content: acc, rating: 0 }));
    S.streaming = null;
    btn.innerHTML = icon('send'); btn.setAttribute('aria-label', t('send')); btn.disabled = true;
    stick();
  }
}

// ---------------------------------------------------------------- tasks
VIEWS.tasks = async (main) => {
  const page = h('div', { class: 'page' }, h('h1', {}, t('tasks')));
  const ta = h('textarea', { rows: 2, placeholder: t('newTask') });
  const sel = h('select', { 'aria-label': t('defaultAgent'), style: 'width:auto' }, h('option', { value: '' }, t('agentAuto')),
    S.state.agents.filter(a => a.available).map(a => h('option', { value: a.id }, a.id === 'model' ? t('builtin') : a.name)));
  const startBtn = h('button', { class: 'btn primary', onclick: async () => {
    if (!ta.value.trim()) return ta.focus();
    startBtn.disabled = true;
    try { await api('/api/tasks', { body: { prompt: ta.value.trim(), agent: sel.value || null } }); ta.value = ''; await draw(); refreshCounts(); }
    finally { startBtn.disabled = false; }
  } }, t('start'));
  const list = h('div', { class: 'list' });
  page.append(h('div', { class: 'card' }, ta, h('div', { class: 'row', style: 'margin-top:10px;justify-content:flex-end' }, sel, startBtn)), h('h2', {}, ''), list);
  main.append(page);
  async function draw() {
    const tasks = await api('/api/tasks');
    if (!tasks.length) return list.replaceChildren(h('div', { class: 'empty' }, t('noTasks')));
    list.replaceChildren(...tasks.map(taskEl));
  }
  S.redrawTasks = draw;
  await draw();
};

function taskEl(task) {
  const body = h('div');
  const card = h('div', { class: 'card task', 'data-id': task.id },
    h('div', { class: 'row' },
      h('span', { class: 'pill s-' + task.status, html: '<i></i>' + esc(t('s_' + task.status)) }),
      h('span', { class: 'title grow' }, task.title),
      h('span', { class: 'muted small' }, agentName(task.agent) + ' · ' + ago(task.created))), body);
  const open = async () => {
    const full = await api('/api/tasks/' + task.id);
    const btns = h('div', { class: 'row', style: 'margin-top:10px' });
    if (['queued', 'running'].includes(full.status)) btns.append(h('button', { class: 'btn', onclick: async e => { e.stopPropagation(); await api(`/api/tasks/${task.id}/cancel`, { body: {} }); } }, t('cancel')));
    else btns.append(h('button', { class: 'btn', onclick: async e => { e.stopPropagation(); await api(`/api/tasks/${task.id}/retry`, { body: {} }); S.redrawTasks && S.redrawTasks(); } }, t('retry')));
    if (full.conversation_id) btns.append(h('button', { class: 'btn ghost', onclick: e => { e.stopPropagation(); go('chat/' + full.conversation_id); } }, t('openChat')));
    const text = full.status === 'running' || full.status === 'queued' ? full.log : (full.result || full.log);
    body.replaceChildren(h('div', { class: 'log' }, text || '…'), btns);
    const log = $('.log', body); log.scrollTop = log.scrollHeight;
  };
  card.onclick = () => {
    if (S.taskOpen.has(task.id)) { S.taskOpen.delete(task.id); body.replaceChildren(); } else { S.taskOpen.add(task.id); open(); }
  };
  if (S.taskOpen.has(task.id)) open();
  return card;
}

// ---------------------------------------------------------------- knowledge
VIEWS.knowledge = async (main) => {
  const page = h('div', { class: 'page' }, h('h1', {}, t('knowledge')));
  main.append(page);
  const file = h('input', { type: 'file', multiple: true, hidden: true, accept: '.md,.markdown,.txt,.rst,.org,.csv,.json,.yaml,.yml,.html,.htm' });
  const drop = h('div', { class: 'drop', tabindex: 0, role: 'button', onclick: () => file.click(), onkeydown: e => { if (e.key === 'Enter') file.click(); } }, t('dropFiles'));
  const upload = async files => {
    let n = 0;
    for (const f of files) { if (f.size > 2e6) continue; await api('/api/knowledge/upload', { body: { name: f.name, content: await f.text() } }); n++; }
    toast(t('uploaded', { n })); draw();
  };
  file.onchange = () => upload([...file.files]);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); upload([...e.dataTransfer.files]); };

  const folderInput = h('input', { type: 'text', placeholder: t('addFolder') });
  const addFolder = async () => {
    if (!folderInput.value.trim()) return;
    try { await api('/api/knowledge/folders', { body: { path: folderInput.value.trim() } }); folderInput.value = ''; draw(); } catch (e) { toast(e.message); }
  };
  folderInput.addEventListener('keydown', e => { if (e.key === 'Enter') addFolder(); });
  const folders = h('div', { class: 'list' });
  const q = h('input', { type: 'text', placeholder: t('searchKnowledge') });
  const hits = h('div');
  let timer;
  q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(async () => {
    if (!q.value.trim()) return hits.replaceChildren();
    const rows = await api('/api/knowledge/search?q=' + encodeURIComponent(q.value));
    hits.replaceChildren(...rows.map(r => h('div', { class: 'hit' }, h('b', {}, r.title), h('p', {}, r.text.slice(0, 280)))));
  }, 250); });
  const docs = h('div');
  const head = h('h3', {});
  page.append(
    h('div', { class: 'two' },
      h('div', { class: 'card' }, drop, file),
      h('div', { class: 'card' }, h('h3', {}, t('folders')), folders, h('div', { class: 'row', style: 'margin-top:10px' }, folderInput, h('button', { class: 'btn', onclick: addFolder }, t('add'))))),
    h('div', { class: 'card', style: 'margin-top:18px' }, q, hits),
    h('div', { class: 'card', style: 'margin-top:18px' }, h('div', { class: 'row' }, head, h('span', { class: 'grow' }),
      h('button', { class: 'btn ghost', onclick: async () => { await api('/api/knowledge/reindex', { body: {} }); draw(); } }, t('reindex'))), docs));
  async function draw() {
    const k = await api('/api/knowledge');
    const mine = k.folders[0];
    folders.replaceChildren(...k.folders.map((f, i) => h('div', { class: 'row small' }, h('code', { class: 'k grow', style: 'overflow:hidden;text-overflow:ellipsis' }, f),
      i === 0 ? null : h('button', { class: 'icon-btn', 'aria-label': '×', html: icon('x'), onclick: async () => {
        await api('/api/knowledge/folders', { body: { path: cfg().knowledge.folders[i - 1], remove: true } }); await loadState(); draw();
      } }))));
    head.textContent = `${t('docs')} · ${k.docs} · ${k.chunks} ${t('chunks')}`;
    docs.replaceChildren(...(k.items.length ? [] : [h('div', { class: 'empty' }, t('noDocs'))]),
      ...k.items.map(d => h('div', { class: 'doc' }, h('span', { class: 'grow' }, h('div', {}, d.title), h('div', { class: 'muted small' }, d.path)),
        d.path.startsWith(mine) ? h('button', { class: 'icon-btn', 'aria-label': '×', html: icon('trash'), onclick: async () => { await api('/api/knowledge/docs/' + d.id, { method: 'DELETE' }); draw(); } }) : null)));
  }
  await draw();
};

// ---------------------------------------------------------------- memory & lessons
VIEWS.memory = async (main) => {
  const page = h('div', { class: 'page' }, h('h1', {}, t('memory')));
  main.append(page);
  const memList = h('div', { class: 'list' });
  const lessonList = h('div', { class: 'list' });
  const memInput = h('input', { type: 'text', placeholder: t('addMemory') });
  const lessonInput = h('input', { type: 'text', placeholder: t('addLesson') });
  memInput.addEventListener('keydown', async e => { if (e.key === 'Enter' && !e.isComposing && memInput.value.trim()) { await api('/api/memories', { body: { text: memInput.value } }); memInput.value = ''; drawMem(); } });
  lessonInput.addEventListener('keydown', async e => { if (e.key === 'Enter' && !e.isComposing && lessonInput.value.trim()) { await api('/api/lessons', { body: { text: lessonInput.value } }); lessonInput.value = ''; drawLessons(); } });
  const reflectBtn = h('button', { class: 'btn', html: icon('spark') + esc(t('reflectNow')), onclick: async () => {
    reflectBtn.disabled = true;
    try { const r = await api('/api/reflect', { body: {} }); toast(r.length ? t('reflected', { n: r.length }) : t('nothingNew')); drawLessons(); }
    catch (e) { toast(e.message); } finally { reflectBtn.disabled = false; }
  } });
  page.append(h('div', { class: 'two' },
    h('div', { class: 'card' }, h('h3', {}, t('aboutYou')), memInput, h('div', { style: 'margin-top:8px' }, memList)),
    h('div', { class: 'card' }, h('div', { class: 'row' }, h('h3', { class: 'grow' }, t('lessons')), reflectBtn), lessonInput, h('div', { style: 'margin-top:8px' }, lessonList))));

  async function drawMem() {
    const rows = await api('/api/memories');
    if (!rows.length) return memList.replaceChildren(h('div', { class: 'empty' }, t('noMemories')));
    memList.replaceChildren(...rows.map(m => {
      const text = h('div', { class: 'text', contenteditable: 'true', spellcheck: 'false' }, m.text);
      text.addEventListener('blur', () => { if (text.textContent.trim() !== m.text) api('/api/memories/' + m.id, { body: { text: text.textContent } }).then(() => toast(t('saved'))); });
      text.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); text.blur(); } });
      return h('div', { class: 'mem' }, text,
        h('button', { class: 'icon-btn' + (m.pinned ? ' on' : ''), title: 'pin', 'aria-pressed': m.pinned ? 'true' : 'false', html: icon('pin'), onclick: async () => { await api('/api/memories/' + m.id, { body: { pinned: !m.pinned } }); drawMem(); } }),
        h('button', { class: 'icon-btn', 'aria-label': '×', html: icon('trash'), onclick: async () => { await api('/api/memories/' + m.id, { method: 'DELETE' }); drawMem(); } }));
    }));
  }
  async function drawLessons() {
    const rows = await api('/api/lessons');
    refreshCounts();
    if (!rows.length) return lessonList.replaceChildren(h('div', { class: 'empty' }, t('noLessons')));
    lessonList.replaceChildren(...rows.map(l => {
      const decide = status => async () => { await api('/api/lessons/' + l.id, { body: { status } }); drawLessons(); };
      if (l.status === 'proposed') return h('div', { class: 'card lesson proposed' }, h('div', {}, l.text),
        h('div', { class: 'row', style: 'margin-top:10px' }, h('span', { class: 'pill' }, t('proposed')), h('span', { class: 'grow' }),
          h('button', { class: 'btn ghost', onclick: decide('dismissed') }, t('dismiss')), h('button', { class: 'btn primary', onclick: decide('active') }, t('adopt'))));
      const sw = h('input', { type: 'checkbox', 'aria-label': l.text });
      sw.checked = l.status === 'active';
      sw.onchange = () => decide(sw.checked ? 'active' : 'paused')();
      return h('div', { class: 'mem' }, h('div', { class: 'text' + (l.status === 'paused' ? ' muted' : '') }, l.text), h('label', { class: 'switch' }, sw, h('span')),
        h('button', { class: 'icon-btn', 'aria-label': '×', html: icon('trash'), onclick: decide('dismissed') }));
    }));
  }
  await Promise.all([drawMem(), drawLessons()]);
};

// ---------------------------------------------------------------- dashboard
function barChart(series, key, label) {
  const W = 420, H = 150, pad = { l: 34, r: 6, t: 10, b: 22 };
  const max = Math.max(1, ...series.map(s => s[key]));
  const nice = (() => { const p = Math.pow(10, Math.floor(Math.log10(max))); return [1, 2, 4, 6, 8, 10].map(k => k * p).find(v => v >= max); })();
  const bw = (W - pad.l - pad.r) / series.length;
  const y = v => pad.t + (H - pad.t - pad.b) * (1 - v / nice);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">`;
  for (const g of [0, .5, 1]) svg += `<line class="grid" x1="${pad.l}" x2="${W - pad.r}" y1="${y(nice * g)}" y2="${y(nice * g)}"/><text x="${pad.l - 6}" y="${y(nice * g) + 4}" text-anchor="end">${fmt(Math.round(nice * g))}</text>`;
  series.forEach((s, i) => {
    const v = s[key], x = pad.l + i * bw + bw * .18, w = bw * .64, top = y(v), base = y(0), hgt = Math.max(0, base - top);
    const r = Math.min(4, w / 2, hgt);
    const d = hgt <= 0 ? '' : `M${x},${base}V${top + r}Q${x},${top} ${x + r},${top}H${x + w - r}Q${x + w},${top} ${x + w},${top + r}V${base}Z`;
    svg += `<path class="bar" data-i="${i}" d="${d}"/><rect data-i="${i}" x="${pad.l + i * bw}" y="${pad.t}" width="${bw}" height="${H - pad.t - pad.b}" fill="transparent"/>`;
    if ((series.length - 1 - i) % Math.ceil(series.length / 7) === 0) svg += `<text x="${x + w / 2}" y="${H - 6}" text-anchor="middle">${s.day.slice(5)}</text>`;
  });
  svg += '</svg>';
  const box = h('div', { class: 'chart', html: svg });
  const tip = h('div', { class: 'tip' });
  box.append(tip);
  box.addEventListener('pointermove', e => {
    const i = e.target.dataset?.i;
    if (i == null) return;
    const s = series[+i], rect = box.getBoundingClientRect(), svgEl = $('svg', box), scale = svgEl.clientWidth / W;
    tip.textContent = `${s.day} · ${fmt(s[key])}`;
    tip.style.left = (pad.l + (+i + .5) * bw) * scale + 'px';
    tip.style.top = y(s[key]) * scale + 'px';
    tip.classList.add('on');
    box.querySelectorAll('.bar').forEach(b => b.classList.toggle('dim', b.dataset.i !== i));
    void rect;
  });
  box.addEventListener('pointerleave', () => { tip.classList.remove('on'); box.querySelectorAll('.bar').forEach(b => b.classList.remove('dim')); });
  return box;
}

VIEWS.dashboard = async (main) => {
  const d = await api('/api/stats?days=14');
  const tot = d.totals;
  d.series.forEach(s => { s.tokens = s.tokens_in + s.tokens_out; });
  const fbTotal = d.feedback.up + d.feedback.down;
  const kpi = (k, v) => h('div', { class: 'card kpi' }, h('div', { class: 'v' }, v), h('div', { class: 'k' }, k));
  const statuses = ['running', 'done', 'failed', 'cancelled'].filter(s => d.tasks[s]);
  main.append(h('div', { class: 'page' },
    h('div', { class: 'row' }, h('h1', { class: 'grow' }, t('dashboard')), h('span', { class: 'muted small' }, t('last14'))),
    h('div', { class: 'kpis' },
      kpi(t('k_messages'), fmt(tot.messages)), kpi(t('k_tokens'), fmt(tot.tokens_in + tot.tokens_out)),
      kpi(t('k_success'), d.task_success == null ? '—' : Math.round(d.task_success * 100) + '%'),
      kpi(t('k_satisfaction'), fbTotal ? Math.round(d.feedback.up / fbTotal * 100) + '%' : '—'),
      kpi(t('k_memories'), fmt(tot.memories)), kpi(t('k_docs'), fmt(tot.docs)), kpi(t('k_lessons'), fmt(tot.lessons_active))),
    h('div', { class: 'charts' },
      h('div', { class: 'card' }, h('h3', {}, t('perDayMessages')), barChart(d.series, 'messages', t('perDayMessages'))),
      h('div', { class: 'card' }, h('h3', {}, t('perDayTokens')), barChart(d.series, 'tokens', t('perDayTokens')))),
    h('div', { class: 'charts' },
      h('div', { class: 'card' }, h('h3', {}, t('modelUsage')), h('table', { class: 'plain' },
        h('tr', {}, h('th', {}, t('model')), h('th', { class: 'num' }, t('calls')), h('th', { class: 'num' }, 'Token')),
        d.models.length ? d.models.map(m => h('tr', {}, h('td', {}, m.model || m.provider), h('td', { class: 'num' }, fmt(m.calls)), h('td', { class: 'num' }, fmt(m.tokens_in + m.tokens_out))))
          : h('tr', {}, h('td', { class: 'muted', colspan: 3 }, '—')))),
      h('div', { class: 'card' }, h('h3', {}, t('agentsUsage')),
        h('div', { class: 'row wrap', style: 'margin-bottom:10px' }, statuses.map(s => h('span', { class: 'pill s-' + s, html: `<i></i>${esc(t('s_' + s))} ${d.tasks[s]}` }))),
        h('table', { class: 'plain' }, d.agents.length ? d.agents.map(a => h('tr', {}, h('td', {}, agentName(a.agent)), h('td', { class: 'num' }, `${a.done || 0} / ${a.n}`)))
          : h('tr', {}, h('td', { class: 'muted' }, '—')))))));
};

// ---------------------------------------------------------------- settings (pieces are reused by onboarding)
const PROVIDERS = ['openai', 'anthropic', 'deepseek', 'openrouter', 'ollama', 'custom'];
function choiceGrid(options, current, onPick, cols = '') {
  const grid = h('div', { class: 'choices ' + cols });
  const draw = cur => grid.replaceChildren(...options.map(([id, title, sub]) => h('button', { type: 'button', class: 'choice', 'aria-pressed': id === cur ? 'true' : 'false', onclick: () => { draw(id); onPick(id); } },
    h('b', {}, title), h('small', {}, sub))));
  draw(current);
  return grid;
}

function modelForm(onSaved, withDemo = false) {
  const m = { ...cfg().model };
  const wrap = h('div');
  const fields = h('div');
  const status = h('div', { class: 'small', style: 'min-height:22px;margin-top:8px' });
  const list = h('datalist', { id: 'models-' + Math.random().toString(36).slice(2) });
  let tested = m.provider === 'demo' || !!m.model;
  const key = h('input', { type: 'password', autocomplete: 'off', placeholder: 'sk-…' });
  const base = h('input', { type: 'url', placeholder: 'https://…/v1' });
  const model = h('input', { type: 'text', list: list.id, placeholder: t('modelAuto') });
  const fill = () => {
    const p = S.state.presets[m.provider] || {};
    key.value = m.api_key || ''; base.value = m.base_url || ''; model.value = m.model || p.model || '';
    base.placeholder = p.base_url || 'https://…/v1';
    const needBase = ['custom', 'ollama'].includes(m.provider);
    const adv = h('details', { open: needBase || null }, h('summary', { class: 'muted small', style: 'cursor:pointer;margin-top:8px' }, t('advanced')),
      h('label', { class: 'field' }, h('span', {}, t('baseUrl')), base));
    fields.replaceChildren(...(m.provider === 'demo' ? [] : [
      p.needs_key || m.provider === 'custom' ? h('label', { class: 'field' }, h('span', {}, t('apiKey')), key) : null,
      h('label', { class: 'field' }, h('span', {}, t('modelName')), model, list), adv]));
  };
  const collect = () => ({ provider: m.provider, api_key: key.value, base_url: base.value.trim(), model: model.value.trim() });
  const testBtn = h('button', { class: 'btn', type: 'button', onclick: async () => {
    testBtn.disabled = true; status.className = 'small muted'; status.replaceChildren(h('span', { class: 'spin' }), ' ', t('testing'));
    try {
      const r = await api('/api/model/test', { body: collect() });
      model.value = r.model || model.value;
      list.replaceChildren(...r.models.map(x => h('option', { value: x })));
      status.className = 'small test-ok'; status.textContent = '✓ ' + t('testOk', { model: r.model, ms: r.latency_ms });
      tested = true;
      await save();
    } catch (e) { status.className = 'small test-bad'; status.textContent = '✗ ' + e.message.slice(0, 240); tested = false; }
    finally { testBtn.disabled = false; }
  } }, t('test'));
  const save = async () => { S.state = await api('/api/config', { body: { model: collect() } }); onSaved && onSaved(); };
  const grid = choiceGrid(PROVIDERS.map(p => [p, t('p_' + p), t('p_' + p + '_d')]), m.provider, id => {
    const switched = id !== cfg().model.provider;
    Object.assign(m, { provider: id, api_key: switched ? '' : cfg().model.api_key, base_url: switched ? '' : cfg().model.base_url, model: switched ? '' : cfg().model.model });
    tested = false; status.textContent = ''; testBtn.hidden = false; demoBtn.hidden = !withDemo; fill();
  }, 'three');
  const demoBtn = h('button', { class: 'btn ghost', type: 'button', onclick: async () => {
    Object.assign(m, { provider: 'demo', api_key: '', base_url: '', model: '' }); tested = true;
    await save(); grid.querySelectorAll('.choice').forEach(c => c.setAttribute('aria-pressed', 'false'));
    fill(); testBtn.hidden = true; demoBtn.hidden = true; status.className = 'small muted'; status.textContent = t('usingDemo');
  } }, t('useDemo'));
  fill();
  testBtn.hidden = m.provider === 'demo';
  demoBtn.hidden = !withDemo || m.provider === 'demo';
  if (m.provider === 'demo') { status.className = 'small muted'; status.textContent = t('usingDemo'); }
  wrap.append(grid, fields, h('div', { class: 'row', style: 'margin-top:12px' }, testBtn, h('span', { class: 'grow' }), demoBtn), status);
  wrap.isReady = () => tested;
  return wrap;
}

function toneForm(onChange) {
  const a = cfg().assistant;
  const name = h('input', { type: 'text', value: a.name || 'NONO' });
  name.addEventListener('change', () => onChange({ assistant: { name: name.value.trim() || 'NONO' } }));
  const grid = choiceGrid(['concise', 'friendly', 'teacher', 'professional'].map(x => [x, t('t_' + x), t('t_' + x + '_d')]), a.tone, tone => onChange({ assistant: { tone } }), 'four');
  return h('div', {}, h('label', { class: 'field' }, h('span', {}, t('assistantName')), name), h('label', { class: 'field' }, h('span', {}, t('tone'))), grid);
}

function agentsList() {
  return h('div', {}, S.state.agents.filter(a => a.kind !== 'builtin').map(a => h('div', { class: 'agent' },
    h('i', { class: 'dot' + (a.available ? ' on' : '') }), h('span', { class: 'grow' }, a.name),
    h('span', { class: 'muted small' }, a.available ? (a.path || t('detected')) : t('notFound')))));
}

async function patch(p) { S.state = await api('/api/config', { body: p }); setLang(cfg().user.language); toast(t('saved')); }

VIEWS.settings = async (main, tab) => {
  const tabs = [['model', 'model'], ['style', 'style'], ['profile', 'profile'], ['agents', 'agents'], ['access', 'access']];
  tab = tabs.some(x => x[0] === tab) ? tab : 'model';
  const body = h('div');
  const page = h('div', { class: 'page' }, h('h1', {}, t('settings')),
    h('div', { class: 'tabs', role: 'tablist' }, tabs.map(([id, label]) => h('button', { class: 'tab', role: 'tab', 'aria-selected': id === tab ? 'true' : 'false', onclick: () => go('settings/' + id) }, t(label)))), body);
  main.append(page);
  const c = cfg();
  if (tab === 'model') body.append(h('div', { class: 'card' }, modelForm(() => toast(t('saved')), true)));
  if (tab === 'style') {
    const custom = h('textarea', { rows: 4, placeholder: t('customPh') }, c.assistant.custom || '');
    custom.addEventListener('change', () => patch({ assistant: { custom: custom.value } }));
    const sw = h('input', { type: 'checkbox' }); sw.checked = c.memory.auto;
    sw.onchange = () => patch({ memory: { auto: sw.checked } });
    body.append(h('div', { class: 'card' }, toneForm(patch), h('label', { class: 'field' }, h('span', {}, t('custom')), custom),
      h('label', { class: 'row', style: 'margin-top:14px' }, h('span', { class: 'switch' }, sw, h('span')), t('autoMemory'))));
  }
  if (tab === 'profile') {
    const name = h('input', { type: 'text', value: c.user.name || '' });
    name.addEventListener('change', () => patch({ user: { name: name.value.trim() } }));
    const lang = h('select', {}, ['auto', 'zh', 'en'].map(l => h('option', { value: l, selected: c.user.language === l || null }, t('lang_' + l))));
    lang.onchange = async () => { await patch({ user: { language: lang.value } }); route(); };
    body.append(h('div', { class: 'card' }, h('label', { class: 'field' }, h('span', {}, t('yourName')), name), h('label', { class: 'field' }, h('span', {}, t('language')), lang)));
  }
  if (tab === 'agents') {
    const def = h('select', {}, h('option', { value: 'auto' }, t('agentAuto')),
      S.state.agents.filter(a => a.available).map(a => h('option', { value: a.id, selected: c.agents.default === a.id || null }, a.id === 'model' ? t('builtin') : a.name)));
    def.onchange = () => patch({ agents: { default: def.value } });
    const wd = h('input', { type: 'text', value: c.agents.workdir });
    wd.addEventListener('change', () => patch({ agents: { workdir: wd.value.trim() } }));
    const args = S.state.agents.filter(a => a.available && a.kind === 'cli').map(a => {
      const inp = h('input', { type: 'text', value: [].concat(c.agents.args?.[a.id] || []).join(' '), placeholder: a.id === 'claude' ? '--permission-mode acceptEdits' : '' });
      inp.addEventListener('change', () => patch({ agents: { args: { [a.id]: inp.value.trim() } } }));
      return h('label', { class: 'field' }, h('span', {}, `${a.name} · ${t('extraArgs')}`), inp);
    });
    const cName = h('input', { type: 'text', placeholder: t('customAgentName') });
    const cCmd = h('input', { type: 'text', placeholder: 'my-agent --task {prompt}' });
    const addCustom = h('button', { class: 'btn', onclick: async () => {
      if (!cName.value.trim() || !cCmd.value.trim()) return;
      const id = cName.value.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-') || 'custom';
      await patch({ agents: { custom: [...(c.agents.custom || []).filter(x => x.id !== id), { id, name: cName.value.trim(), cmd: cCmd.value.trim() }] } });
      route();
    } }, t('add'));
    body.append(h('div', { class: 'card' }, h('h3', {}, t('detected')), agentsList(),
      h('label', { class: 'field' }, h('span', {}, t('defaultAgent')), def), h('label', { class: 'field' }, h('span', {}, t('workdir')), wd), args,
      h('h3', { style: 'margin-top:18px' }, t('customAgent')),
      (c.agents.custom || []).map(x => h('div', { class: 'agent' }, h('i', { class: 'dot on' }), h('span', { class: 'grow' }, x.name, ' ', h('code', { class: 'k' }, [].concat(x.cmd).join(' '))),
        h('button', { class: 'icon-btn', 'aria-label': '×', html: icon('trash'), onclick: async () => { await patch({ agents: { custom: c.agents.custom.filter(y => y.id !== x.id) } }); route(); } }))),
      h('div', { class: 'row wrap', style: 'margin-top:10px' }, h('div', { style: 'flex:1 1 140px' }, cName), h('div', { style: 'flex:3 1 260px' }, cCmd), addCustom),
      h('p', { class: 'muted small' }, t('customAgentCmd'))));
  }
  if (tab === 'access') {
    body.append(h('div', { class: 'card' },
      h('h3', {}, t('phone')), h('p', { class: 'small', html: t('phoneHow') }),
      h('h3', { style: 'margin-top:18px' }, t('dataDir')), h('code', { class: 'k' }, S.state.home),
      h('div', { class: 'row', style: 'margin-top:18px' }, h('button', { class: 'btn', onclick: () => onboarding(true) }, t('rerunGuide')), h('span', { class: 'grow' }),
        h('span', { class: 'muted small' }, t('version') + ' ' + S.state.version))));
  }
};

// ---------------------------------------------------------------- onboarding
function onboarding(again = false) {
  let step = 0, dir = 1;
  const draft = { user: { ...cfg().user }, assistant: { ...cfg().assistant } };
  const overlay = h('div', { class: 'ob', role: 'dialog', 'aria-modal': 'true' });
  const card = h('div', { class: 'ob-card' });
  overlay.append(card);
  document.body.append(overlay);
  const caps = [['chat', 'cap1'], ['book', 'cap2'], ['brain', 'cap3'], ['bolt', 'cap4'], ['spark', 'cap5'], ['chart', 'cap6']];
  let modelBox = null;
  const steps = [
    () => {
      const name = h('input', { type: 'text', value: draft.user.name, placeholder: LANG === 'zh' ? '例如：小林' : 'e.g. Sam' });
      name.addEventListener('input', () => { draft.user.name = name.value.trim(); });
      const lang = h('select', {}, ['auto', 'zh', 'en'].map(l => h('option', { value: l, selected: draft.user.language === l || null }, t('lang_' + l))));
      lang.onchange = () => { draft.user.language = lang.value; setLang(lang.value); draw(); };
      setTimeout(() => name.focus(), 50);
      return [h('img', { class: 'logo-big', src: '/icon.svg', alt: '' }), h('h2', {}, t('ob_welcome')), h('p', { class: 'lead' }, t('ob_welcome_d')),
        h('div', { class: 'caps' }, caps.map(([ic, k], i) => h('div', { class: 'cap', style: `animation-delay:${80 + i * 50}ms`, html: icon(ic) + esc(t(k)) }))),
        h('label', { class: 'field', style: 'margin-top:18px' }, h('span', {}, t('yourName')), name), h('label', { class: 'field' }, h('span', {}, t('language')), lang)];
    },
    () => { modelBox = modelForm(null); return [h('h2', {}, t('ob_brain')), h('p', { class: 'lead' }, t('ob_brain_d')), modelBox]; },
    () => [h('h2', {}, t('ob_style')), h('p', { class: 'lead' }, t('ob_style_d')), toneForm(p => Object.assign(draft.assistant, p.assistant))],
    () => {
      const folder = h('input', { type: 'text', placeholder: t('addFolder') });
      const add = h('button', { class: 'btn', onclick: async () => {
        if (!folder.value.trim()) return;
        try { await api('/api/knowledge/folders', { body: { path: folder.value.trim() } }); toast('✓ ' + folder.value); folder.value = ''; } catch (e) { toast(e.message); }
      } }, t('add'));
      return [h('h2', {}, t('ob_tools')), h('p', { class: 'lead' }, t('ob_tools_d')),
        h('h3', { class: 'small', style: 'margin:0 0 6px;color:var(--ink-2)' }, t('knowledge')), h('div', { class: 'row' }, folder, add),
        h('h3', { class: 'small', style: 'margin:18px 0 0;color:var(--ink-2)' }, t('agents')), agentsList()];
    },
    () => [h('img', { class: 'logo-big', src: '/icon.svg', alt: '' }), h('h2', {}, t('ob_done')), h('p', { class: 'lead' }, t('ob_done_d')),
      h('div', { class: 'list' }, [['heart', 'ob_tip1'], ['bolt', 'ob_tip2'], ['up', 'ob_tip3']].map(([ic, k], i) => h('div', { class: 'cap', style: `animation-delay:${i * 80}ms`, html: icon(ic) + esc(t(k)) })))],
  ];
  async function finish() {
    S.state = await api('/api/config', { body: { onboarded: true, user: draft.user, assistant: draft.assistant } });
    setLang(cfg().user.language);
    overlay.style.transition = 'opacity .35s'; overlay.style.opacity = '0';
    setTimeout(() => overlay.remove(), 350);
    go('chat');
  }
  function draw() {
    const back = step > 0 ? h('button', { class: 'btn ghost', onclick: () => { step--; dir = -1; draw(); } }, t('back')) : (again ? h('button', { class: 'btn ghost', onclick: () => overlay.remove() }, '×') : h('span'));
    const last = step === steps.length - 1;
    const next = h('button', { class: 'btn primary', onclick: async () => {
      if (step === 1 && modelBox && !modelBox.isReady()) { toast(t('needTest')); return; }
      if (last) return finish();
      if (step === 0 || step === 2) await api('/api/config', { body: { user: draft.user, assistant: draft.assistant } }).then(s => { S.state = s; });
      step++; dir = 1; draw();
    } }, last ? t('begin') : t('next'));
    const extra = step === 1 ? h('button', { class: 'btn ghost', onclick: async () => {
      S.state = await api('/api/config', { body: { model: { provider: 'demo' } } }); step++; dir = 1; draw();
    } }, t('skipDemo')) : null;
    card.replaceChildren(
      h('div', { class: 'ob-steps' }, steps.map((_, i) => h('i', { class: i <= step ? 'on' : '' }))),
      h('div', { class: 'ob-body' + (dir < 0 ? ' back' : '') }, steps[step]()),
      h('div', { class: 'ob-foot' }, back, h('div', { class: 'row' }, extra, next)));
  }
  draw();
}

// ---------------------------------------------------------------- live updates
async function refreshCounts() {
  try { const s = await api('/api/state'); S.state.counts = s.counts; S.state.agents = s.agents; renderNav(); } catch (_) { /* offline */ }
}
function listen() {
  const es = new EventSource('/api/events');
  es.onmessage = e => {
    const ev = JSON.parse(e.data);
    if (ev.kind === 'task') {
      refreshCounts();
      if (S.view === 'tasks' && S.redrawTasks) S.redrawTasks();
      if (['done', 'failed'].includes(ev.task.status) && S.view !== 'tasks')
        toast((ev.task.status === 'done' ? t('taskDone') : t('taskFailed')) + ' · ' + ev.task.title, t('tasks'), () => go('tasks'));
    } else if (ev.kind === 'task_log' && S.view === 'tasks' && S.taskOpen.has(ev.id)) {
      const log = $(`.task[data-id="${ev.id}"] .log`);
      if (log) api('/api/tasks/' + ev.id).then(r => { log.textContent = r.log; log.scrollTop = log.scrollHeight; });
    } else if (ev.kind === 'message' && S.view === 'chat' && S.convId === ev.conversation_id && S.chatBox && !S.streaming) {
      S.chatBox.msgs.append(messageEl(ev.message));
      S.chatBox.scroller.scrollTop = S.chatBox.scroller.scrollHeight;
    } else if (ev.kind === 'lesson' || ev.kind === 'memory') refreshCounts();
  };
}

// ---------------------------------------------------------------- boot
(async function boot() {
  await loadState();
  if (navigator.serviceWorker && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});
  window.addEventListener('hashchange', route);
  await loadConvs();
  await route();
  listen();
  if (!cfg().onboarded) onboarding();
})();
