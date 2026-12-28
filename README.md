# 政策周报（云端定时，不依赖电脑开机）

每周一早上 8 点，GitHub 的服务器替你抓取几个政府栏目的更新，把与煤炭、矿山、智能化相关的新文件发到你的邮箱。

## 一次性配置（约 10 分钟）

### 1. 建仓库
1. 登录 github.com，点右上角 **+** → **New repository**
2. Repository name 填 `policy-weekly`
3. 选 **Public**（公开仓库的定时任务不消耗免费额度）
4. 点 **Create repository**

### 2. 上传文件
1. 在仓库页点 **Add file** → **Upload files**
2. 把本地 `policy-weekly` 文件夹里的 `check.py` 和 `.github` 文件夹一起拖进网页
   - 如果拖不进 `.github`，就手动建：**Add file** → **Create new file**，文件名填 `.github/workflows/weekly.yml`，把内容粘进去
3. 点 **Commit changes**

### 3. 配置邮箱密钥
在仓库页：**Settings** → 左侧 **Secrets and variables** → **Actions** → **New repository secret**，加三条：

| Name | Secret |
|---|---|
| `MAIL_USER` | 你的 QQ 邮箱，如 1225677472@qq.com |
| `MAIL_PASS` | QQ 邮箱的 16 位 SMTP 授权码（不是登录密码） |
| `MAIL_TO` | 收件邮箱，同上 |

授权码获取：mail.qq.com → 设置 → 账号 → 开启 POP3/SMTP 服务 → 短信验证后生成。

### 4. 先手动跑一次
仓库页 **Actions** → 左侧 **政策周报** → 右侧 **Run workflow** → 绿色按钮。
等 1 分钟，日志显示「邮件已发送」，去邮箱收信。第一次会把你没见过的历史条目都发一遍，属于正常。

## 日常使用

- 之后每周一自动运行，只发新出现的文件，不重复。
- 想立刻要一期：**Actions** → **政策周报** → **Run workflow**。
- 换时间：改 `.github/workflows/weekly.yml` 里的 `cron`，注意是 **UTC 时间**，北京时间减 8 小时。
- 换监控栏目：改 `check.py` 里的 `SOURCES` 列表。
- 换关键词：改 `check.py` 里的 `KEYWORDS`。

## 已知限制

- 政府网站改版会导致某个栏目抓不到，日志里会出现「抓取失败」，脚本不会中断，其他栏目照常。
- GitHub 服务器在境外，个别政府站点可能访问受限；若长期抓不到，需要换成国内服务器。
- 只发标题和链接，不做内容解读。需要解读时把链接发我，我来读。
