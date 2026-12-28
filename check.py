# -*- coding: utf-8 -*-
"""每周抓取政府网站政策文件，发现新条目发邮件。

只用 Python 标准库。所需 Secrets：MAIL_USER、MAIL_PASS、MAIL_TO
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

SOURCES = [
    ("国家能源局", "https://www.nea.gov.cn/"),
    ("应急管理部", "https://www.mem.gov.cn/"),
    ("国家矿山安全监察局", "https://www.chinamine-safety.gov.cn/"),
    ("内蒙古自治区能源局", "https://nyj.nmg.gov.cn/"),
    ("内蒙古自治区人民政府", "https://www.nmg.gov.cn/"),
]

KEYWORDS = [
    "煤炭", "煤矿", "矿山", "矿安", "智能化", "安全生产", "能源",
    "保供", "装车", "运输", "智能化改造", "安全监管", "隐患", "事故",
]

# 活动报道类，不是政策文件
NOISE = [
    "会见", "宣讲", "调研", "座谈", "讲座", "培训班", "参观", "慰问",
    "主题党日", "理论学习", "读书班", "运动会", "表彰大会",
]

# 从首页自动找到这些入口，再跟一层进去抓政策栏目
PORTALS = ["政策法规", "政策文件", "通知公告", "政府信息公开", "信息公开"]

SEEN_FILE = "seen.json"
PER_SOURCE = 8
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
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    return re.sub(r"\s+", " ", text).strip()


def extract(html, base):
    items = []
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        href, title = m.group(1), clean(m.group(2))
        if len(title) < 10 or len(title) > 80:
            continue
        if not any(k in title for k in KEYWORDS):
            continue
        if any(n in title for n in NOISE):
            continue
        url = urllib.parse.urljoin(base, href)
        if not url.startswith("http"):
            continue
        if url.rstrip("/") == base.rstrip("/"):
            continue
        items.append({"title": title, "url": url})
    return items


def find_portals(html, base):
    found = []
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        href, title = m.group(1), clean(m.group(2))
        if title in PORTALS:
            url = urllib.parse.urljoin(base, href)
            if url.startswith("http") and url not in found:
                found.append(url)
    return found[:3]


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f).get("urls", []))
    except Exception:
        return set()


def save_seen(urls):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump({"urls": list(urls)[-MAX_SEEN:]}, f, ensure_ascii=False, indent=1)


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
    groups = []
    failures = []
    total = 0

    for name, url in SOURCES:
        try:
            html = fetch(url)
            items = extract(html, url)
            for portal in find_portals(html, url):
                try:
                    items += extract(fetch(portal), portal)
                except Exception:
                    pass
        except Exception as exc:
            failures.append("%s（%s）" % (name, exc))
            continue

        picked = []
        for item in items:
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            picked.append(item)
            if len(picked) >= PER_SOURCE:
                break
        if picked:
            groups.append((name, picked))
            total += len(picked)

    save_seen(seen)
    print("新增 %d 条" % total)
    for f in failures:
        print("抓取失败：" + f)

    if total == 0:
        print("没有新内容，不发邮件")
        return 0

    today = datetime.now().strftime("%Y-%m-%d")
    blocks = []
    for name, picked in groups:
        rows = "".join(
            '<li style="margin-bottom:10px;line-height:1.6">'
            '<a href="%s" style="color:#1a56db;text-decoration:none">%s</a></li>'
            % (i["url"], i["title"]) for i in picked
        )
        blocks.append(
            '<h3 style="font-size:15px;margin:18px 0 8px">%s</h3>'
            '<ol style="padding-left:22px;font-size:14px">%s</ol>' % (name, rows)
        )

    html = (
        '<div style="font-family:-apple-system,Microsoft YaHei,sans-serif;'
        'max-width:700px;margin:0 auto;color:#222">'
        '<h2 style="font-size:18px;border-left:4px solid #e8a020;padding-left:10px">'
        '政策更新 %s（%d 条）</h2>%s'
        '<p style="color:#888;font-size:12px;margin-top:24px">'
        '自动抓取，仅标题与链接，请点开原文核对。</p></div>'
    ) % (today, total, "".join(blocks))

    send_mail("政策更新 %s（%d 条）" % (today, total), html)
    print("邮件已发送")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
