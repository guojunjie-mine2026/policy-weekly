# -*- coding: utf-8 -*-
"""任务三：今日热榜 Top10。抖音热榜 Top5 + 百度热搜 Top5。

与政策周报、每日简报完全独立。所需 Secrets：MAIL_USER、MAIL_PASS、MAIL_TO
"""

import json
import os
import ssl
import smtplib
import urllib.request
from datetime import datetime
from urllib.parse import quote
from email.header import Header
from email.mime.text import MIMEText

DOUYIN_API = "https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/word/"
BAIDU_API = "https://top.baidu.com/api/board?platform=wise&tab=realtime"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                              "Referer": "https://www.douyin.com/"})
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def fmt_hot(value):
    try:
        v = float(value)
    except Exception:
        return ""
    if v >= 100000000:
        return "%.1f亿" % (v / 100000000)
    if v >= 10000:
        return "%.0f万" % (v / 10000)
    return str(int(v))


def douyin_top(n=5):
    data = get_json(DOUYIN_API)
    rows = []
    for item in data.get("word_list", [])[:n]:
        word = item.get("word", "").strip()
        if not word:
            continue
        rows.append({
            "title": word,
            "hot": fmt_hot(item.get("hot_value")),
            "url": "https://www.douyin.com/search/" + quote(word),
            "source": "抖音热榜",
        })
    return rows


def baidu_top(n=5):
    data = get_json(BAIDU_API)
    items = data["data"]["cards"][0]["content"][0]["content"]
    rows = []
    for item in items:
        word = (item.get("word") or item.get("query") or "").strip()
        if not word:
            continue
        url = item.get("url") or "https://www.baidu.com/s?wd=" + quote(word)
        rows.append({
            "title": word,
            "hot": fmt_hot(item.get("hotScore", "")),
            "url": url,
            "source": "百度热搜",
        })
        if len(rows) >= n:
            break
    return rows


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
    rows = []
    failures = []
    for name, func in (("抖音热榜", douyin_top), ("百度热搜", baidu_top)):
        try:
            rows += func(5)
        except Exception as exc:
            failures.append("%s（%s）" % (name, exc))

    print("取到 %d 条" % len(rows))
    for r in rows:
        print("  %s | %s | %s" % (r["source"], r["title"], r["hot"]))
    for f in failures:
        print("抓取失败：" + f)

    if not rows:
        print("没有取到热榜，不发邮件")
        return 0

    today = datetime.now().strftime("%Y-%m-%d")
    cells = []
    for i, r in enumerate(rows, 1):
        hot = ('<span style="color:#c2410c;font-size:12px;margin-left:6px">%s</span>'
               % r["hot"]) if r["hot"] else ""
        cells.append(
            '<tr>'
            '<td style="padding:10px 6px;border-bottom:1px solid #eee;color:#999;'
            'font-size:13px;width:28px">%d</td>'
            '<td style="padding:10px 6px;border-bottom:1px solid #eee">'
            '<a href="%s" style="color:#1a56db;text-decoration:none;font-size:14px">%s</a>%s'
            '<div style="color:#aaa;font-size:11px;margin-top:2px">%s</div></td>'
            '</tr>' % (i, r["url"], r["title"], hot, r["source"])
        )

    html = (
        '<div style="font-family:-apple-system,Microsoft YaHei,sans-serif;'
        'max-width:700px;margin:0 auto;color:#222">'
        '<h1 style="font-size:19px;margin-bottom:4px">今日热榜 %s</h1>'
        '<p style="color:#888;font-size:12px;margin-top:0">'
        '抖音热榜 Top5 · 百度热搜 Top5</p>'
        '<table style="width:100%%;border-collapse:collapse">%s</table>'
        '<p style="color:#aaa;font-size:11px;margin-top:24px">'
        '自动抓取，仅标题与链接。</p></div>'
    ) % (today, "".join(cells))

    if failures:
        html = html.replace("</div>", '<p style="color:#b91c1c;font-size:12px">'
                                       + "；".join(failures) + "</p></div>")

    send_mail("今日热榜 %s（%d 条）" % (today, len(rows)), html)
    print("邮件已发送")


if __name__ == "__main__":
    raise SystemExit(main())

