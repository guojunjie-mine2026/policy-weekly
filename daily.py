# -*- coding: utf-8 -*-
"""任务二：每日简报。煤炭价格（含前一交易日对比）+ 热度学习内容。

与政策周报完全独立。所需 Secrets：MAIL_USER、MAIL_PASS、MAIL_TO
"""

import json
import os
import re
import smtplib
import ssl
import urllib.request
from datetime import datetime
from email.header import Header
from email.mime.text import MIMEText

PRICE_URL = "https://www.cctd.com.cn/"
PRICE_TARGETS = [
    ("环渤海现货5500", "港口 5500K 现货"),
    ("环渤海现货5000", "港口 5000K 现货"),
    ("环渤海现货4500", "港口 4500K 现货"),
    ("综合交易5500", "综合交易 5500K"),
    ("年度长协5500", "年度长协 5500K"),
]

HOT_FEEDS = [
    ("量子位（AI 前沿）", "https://www.qbitai.com/feed", 2),
    ("少数派（科技生活）", "https://sspai.com/feed", 2),
    ("IT之家（科技要闻）", "https://www.ithome.com/rss/", 2),
]

PRICE_FILE = "prices.json"
HOT_SEEN_FILE = "seen_hot.json"
MAX_SEEN = 2000
MAX_HISTORY = 12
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
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    return re.sub(r"\s+", " ", text).strip()


def get_prices():
    text = clean(fetch(PRICE_URL))
    rows = []
    for label, name in PRICE_TARGETS:
        idx = text.find(label)
        if idx < 0:
            continue
        seg = text[idx: idx + 90]
        m_price = re.search(r"(\d+(?:\.\d+)?)\s*元/吨", seg)
        if not m_price:
            continue
        m_date = re.search(r"日期：(\d{2}-\d{2})", seg)
        rows.append({
            "name": name,
            "price": m_price.group(1),
            "date": m_date.group(1) if m_date else "",
        })
    return rows


def load_prev_prices():
    if not os.path.exists(PRICE_FILE):
        return {}
    try:
        with open(PRICE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def normalize_history(value):
    """兼容旧格式 {"price":..,"date":..} 与新的列表格式。"""
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict) and x.get("date") and x.get("price")]
    if isinstance(value, dict) and value.get("price"):
        return [{"date": value.get("date", ""), "price": value["price"]}]
    return []


def apply_change(rows, prev):
    """用历史记录算出与前一交易日（日期不同）的差值和幅度。"""
    for r in rows:
        hist = normalize_history(prev.get(r["name"]))
        r["prev"] = ""
        r["prev_date"] = ""
        r["diff"] = ""
        r["pct"] = ""
        earlier = [h for h in hist if h["date"] != r["date"]]
        if not earlier:
            continue
        last = earlier[-1]
        try:
            cur = float(r["price"])
            old = float(last["price"])
        except Exception:
            continue
        if old == 0:
            continue
        r["prev"] = last["price"]
        r["prev_date"] = last["date"]
        r["diff"] = cur - old
        r["pct"] = (cur - old) / old * 100
    return rows


def save_prices(rows, prev):
    for r in rows:
        hist = normalize_history(prev.get(r["name"]))
        if hist and hist[-1]["date"] == r["date"]:
            hist[-1]["price"] = r["price"]
        else:
            hist.append({"date": r["date"], "price": r["price"]})
        prev[r["name"]] = hist[-MAX_HISTORY:]
    with open(PRICE_FILE, "w", encoding="utf-8") as f:
        json.dump(prev, f, ensure_ascii=False, indent=1)


def parse_feed(url, limit):
    html = fetch(url)
    items = []
    for block in re.findall(r"<item[^>]*>(.*?)</item>", html, re.I | re.S):
        m_title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", block, re.I | re.S)
        m_link = re.search(r"<link>(.*?)</link>", block, re.I | re.S)
        if not m_title or not m_link:
            continue
        title = clean(m_title.group(1))
        link = m_link.group(1).strip()
        if not title or not link.startswith("http"):
            continue
        items.append({"title": title, "url": link})
        if len(items) >= limit:
            break
    return items


def load_seen():
    if not os.path.exists(HOT_SEEN_FILE):
        return []
    try:
        with open(HOT_SEEN_FILE, "r", encoding="utf-8") as f:
            return json.load(f).get("urls", [])
    except Exception:
        return []


def save_seen(urls):
    with open(HOT_SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump({"urls": urls[-MAX_SEEN:]}, f, ensure_ascii=False, indent=1)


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


def fmt_num(value, signed=False):
    text = ("%+.2f" if signed else "%.2f") % value
    return text[:-3] if text.endswith(".00") else text


def price_html(rows):
    if not rows:
        return ('<p style="color:#b91c1c;font-size:13px">今日价格未取到，'
                '可能是来源网站结构变动。</p>')
    cells = []
    for row in rows:
        if row["diff"] == "":
            diff_text, pct_text, color = "—", "首次记录", "#999"
        elif abs(row["diff"]) < 0.005:
            diff_text, pct_text, color = "0", "持平", "#666"
        elif row["diff"] > 0:
            diff_text = "+" + fmt_num(row["diff"])
            pct_text = "+%.2f%%" % row["pct"]
            color = "#c2410c"
        else:
            diff_text = fmt_num(row["diff"])
            pct_text = "%.2f%%" % row["pct"]
            color = "#0a7a3f"
        prev_text = ("%s <span style=\"color:#999;font-size:11px\">%s</span>"
                     % (fmt_num(float(row["prev"])), row["prev_date"])) if row["prev"] else "—"
        cells.append(
            '<tr>'
            '<td style="padding:8px 6px;border-bottom:1px solid #eee;font-size:13px">%s</td>'
            '<td style="padding:8px 6px;border-bottom:1px solid #eee;font-size:13px;'
            'color:#666;text-align:right">%s</td>'
            '<td style="padding:8px 6px;border-bottom:1px solid #eee;font-size:15px;'
            'font-weight:600;text-align:right">%s</td>'
            '<td style="padding:8px 6px;border-bottom:1px solid #eee;font-size:13px;'
            'color:%s;text-align:right;white-space:nowrap">%s</td>'
            '<td style="padding:8px 6px;border-bottom:1px solid #eee;font-size:12px;'
            'color:%s;text-align:right;white-space:nowrap">%s</td>'
            '</tr>' % (row["name"], prev_text, fmt_num(float(row["price"])),
                       color, diff_text, color, pct_text)
        )
    return (
        '<table style="width:100%%;border-collapse:collapse">'
        '<tr style="color:#888;font-size:12px">'
        '<th style="text-align:left;padding:6px">品种</th>'
        '<th style="text-align:right;padding:6px">前一交易日</th>'
        '<th style="text-align:right;padding:6px">今日</th>'
        '<th style="text-align:right;padding:6px">涨跌</th>'
        '<th style="text-align:right;padding:6px">幅度</th></tr>%s</table>'
    ) % "".join(cells)


def main():
    failures = []

    prices = []
    prev_data = load_prev_prices()
    try:
        prices = apply_change(get_prices(), prev_data)
        if prices:
            save_prices(prices, prev_data)
    except Exception as exc:
        failures.append("煤炭价格（%s）" % exc)

    seen = load_seen()
    hot_groups = []
    for name, feed, limit in HOT_FEEDS:
        try:
            entries = parse_feed(feed, limit)
        except Exception as exc:
            failures.append("%s（%s）" % (name, exc))
            continue
        picked = [e for e in entries if e["url"] not in seen]
        for e in picked:
            seen.append(e["url"])
        if picked:
            hot_groups.append((name, picked))
    save_seen(seen)

    moved = [r for r in prices if r["diff"] != "" and abs(r["diff"]) >= 0.005]
    print("价格 %d 条，变动 %d 条，热点 %d 条"
          % (len(prices), len(moved), sum(len(p) for _, p in hot_groups)))
    for f in failures:
        print("抓取失败：" + f)

    today = datetime.now().strftime("%Y-%m-%d")

    if moved:
        head = "；".join(
            "%s %s元(%s%s)" % (r["name"], fmt_num(float(r["price"])),
                              "+" if r["diff"] > 0 else "",
                              fmt_num(r["diff"]))
            for r in moved[:2])
    else:
        head = "煤价持平"

    hot_html = ""
    if hot_groups:
        blocks = []
        for name, picked in hot_groups:
            rows = "".join(
                '<li style="margin-bottom:10px;line-height:1.6">'
                '<a href="%s" style="color:#1a56db;text-decoration:none">%s</a></li>'
                % (i["url"], i["title"]) for i in picked)
            blocks.append('<h3 style="font-size:15px;margin:18px 0 8px;color:#5c656c">%s</h3>'
                          '<ul style="padding-left:22px;font-size:14px">%s</ul>' % (name, rows))
        hot_html = ('<h2 style="font-size:18px;border-left:4px solid #1a56db;'
                    'padding-left:10px;margin-top:30px">值得了解</h2>%s'
                    % "".join(blocks))

    html = (
        '<div style="font-family:-apple-system,Microsoft YaHei,sans-serif;'
        'max-width:760px;margin:0 auto;color:#222">'
        '<h1 style="font-size:19px;margin-bottom:4px">每日简报 %s</h1>'
        '<p style="color:#888;font-size:12px;margin-top:0">煤价 · 新知</p>'
        '<h2 style="font-size:18px;border-left:4px solid #c2410c;'
        'padding-left:10px;margin-top:24px">煤炭价格</h2>%s'
        '<p style="color:#888;font-size:12px;line-height:1.7">'
        '来源：中国煤炭市场网（CCTD）｜单位：元/吨<br>'
        '“前一交易日”为此前最近一次不同报价日期，括号内为该价格日期；'
        '涨跌 = 今日 − 前一交易日。</p>'
        '%s'
        '<p style="color:#aaa;font-size:11px;margin-top:28px">'
        '自动抓取，仅标题与链接，请点原文核对。</p></div>'
    ) % (today, price_html(prices), hot_html)

    send_mail("每日简报 %s｜%s" % (today, head), html)
    print("邮件已发送")


if __name__ == "__main__":
    raise SystemExit(main())
