# -*- coding: utf-8 -*-
"""每周抓取政府网站，发现与煤炭/矿山/智能化相关的新文件，发邮件提醒。

只用 Python 标准库，不需要安装任何依赖。
所需环境变量：MAIL_USER（发件邮箱）、MAIL_PASS（SMTP 授权码）、MAIL_TO（收件邮箱）
"""

import json
import os
import re
import smtplib
import ssl
import urllib.parse
import urllib.request
from datetime import datetime
from email.header import Header
from email.mime.text import MIMEText

# 要盯的栏目：改成你关心的地址即可，name 只用于邮件里显示来源
SOURCES = [
    {"name": "国家能源局", "url": "https://www.nea.gov.cn/policy/"},
    {"name": "国家能源局-通知公告", "url": "https://www.nea.gov.cn/xxgk/index.htm"},
    {"name": "应急管理部-政策文件", "url": "https://www.mem.gov.cn/gk/zfxxgkpt/fdzdgknr/"},
    {"name": "应急管理部-通知公告", "url": "https://www.mem.gov.cn/gk/tzgg/"},
    {"name": "国家矿山安全监察局", "url": "https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/"},
    {"name": "内蒙古自治区能源局", "url": "https://nyj.nmg.gov.cn/zwgk/zfxxgk/fdzdgknr/"},
    {"name": "内蒙古自治区人民政府-政策文件", "url": "https://www.nmg.gov.cn/zwgk/zfxxgk/zfgb/"},
]

# 标题里出现任一词才算相关，避免整站噪音
KEYWORDS = [
    "煤炭", "煤矿", "矿山", "矿安", "智能化", "安全生产", "能源",
    "保供", "装车", "运输", "智能化改造", "安全监管", "隐患", "事故",
]

SEEN_FILE = "seen.json"
MAX_SEEN = 5000
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
        raw = resp.read()
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def clean(text):
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    return re.sub(r"\s+", " ", text).strip()


def extract_links(html, base):
    items = []
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        href, title = m.group(1), clean(m.group(2))
        if len(title) < 8:
            continue
        if not any(k in title for k in KEYWORDS):
            continue
        url = urllib.parse.urljoin(base, href)
        if not url.startswith("http"):
            continue
        items.append({"title": title, "url": url})
    return items


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except ValueError:
            return set()
    return set(data.get("urls", []))


def save_seen(urls):
    urls = list(urls)[-MAX_SEEN:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump({"urls": urls}, f, ensure_ascii=False, indent=1)


def send_mail(subject, html):
    user = os.environ["MAIL_USER"]
    password = os.environ["MAIL_PASS"]
    to_addr = os.environ.get("MAIL_TO", user)

    msg = MIMEText(html, "html", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = user
    msg["To"] = to_addr

    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.qq.com", 465, context=ctx) as server:
        server.login(user, password)
        server.sendmail(user, [to_addr], msg.as_string())


def main():
    seen = load_seen()
    fresh = []
    failed = []

    for src in SOURCES:
        try:
            html = fetch(src["url"])
            items = extract_links(html, src["url"])
        except Exception as exc:  # 站点改版或网络问题，记下来但不中断
            failed.append("%s（%s）" % (src["name"], exc))
            continue
        for item in items:
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            item["source"] = src["name"]
            fresh.append(item)

    # 同一个链接可能出现在多个栏目，去重
    uniq = {}
    for item in fresh:
        uniq.setdefault(item["url"], item)
    fresh = list(uniq.values())

    save_seen(seen)

    print("抓取完成，新增 %d 条" % len(fresh))
    for f in failed:
        print("抓取失败：" + f)

    if not fresh:
        print("没有新内容，不发邮件")
        return 0

    today = datetime.now().strftime("%Y-%m-%d")
    rows = "".join(
        '<li style="margin-bottom:12px;line-height:1.7">'
        '<a href="%s" style="color:#1a56db;text-decoration:none">%s</a>'
        '<br><span style="color:#888;font-size:12px">来源：%s</span></li>'
        % (i["url"], i["title"], i["source"])
        for i in fresh
    )
    html = (
        '<div style="font-family:-apple-system,Microsoft YaHei,sans-serif;'
        'max-width:680px;margin:0 auto;color:#222">'
        '<h2 style="font-size:18px;border-left:4px solid #e8a020;padding-left:10px">'
        "政策更新 %s（%d 条）</h2>"
        '<ol style="padding-left:20px;font-size:14px">%s</ol>'
        '<p style="color:#888;font-size:12px;margin-top:24px">'
        "自动抓取，仅标题与链接，请点开原文核对。</p></div>"
    ) % (today, len(fresh), rows)

    send_mail("政策更新 %s（%d 条）" % (today, len(fresh)), html)
    print("邮件已发送")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
