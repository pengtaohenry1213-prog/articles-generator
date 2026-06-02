#!/usr/bin/env python3
"""
Fetch and process Toutiao articles for jinritoutiao-articles skill.
Handles: fetching, dedup against history, rewriting, saving articles with AI-generated images.
"""
import json, sys, os, re, subprocess
from datetime import datetime

# ── Config ─────────────────────────────────────────────────────────────────
OUTPUT_DIR = "/Users/taopeng/Desktop/天意/henrypt 的日志/我的日志/AI/今日头条/articles"
ARTICLES_DIR = OUTPUT_DIR
HISTORY_FILE = os.path.join(OUTPUT_DIR, "history.json")
SOURCES_FILE = os.path.join(OUTPUT_DIR, "sources.json")

# ── Sources ────────────────────────────────────────────────────────────────
def load_sources():
    if os.path.exists(SOURCES_FILE):
        with open(SOURCES_FILE, encoding="utf-8") as f:
            srcs = json.load(f)
            return sorted([s for s in srcs if s.get("enabled", True)], key=lambda x: x.get("priority", 99))
    # fallback default
    return [
        {"name": "jinritoutiao", "api": "https://www.toutiao.com/api/pc/feed/?max_behot_time=0&category=__all__&tab_name=推荐", "priority": 1},
        {"name": "google_news", "search_api": "https://www.google.com/search?q={keyword}&tbm=nws", "priority": 2},
    ]

# ── History ────────────────────────────────────────────────────────────────
def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"generated": [], "last_run": ""}

def save_history(history):
    history["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

# ── Fetch ───────────────────────────────────────────────────────────────────
def fetch_articles(count=50):
    url = (
        "https://www.toutiao.com/api/pc/feed/"
        "?max_behot_time=0&category=__all__&tab_name=推荐"
    )
    r = subprocess.run(
        ["curl", "-s", "-A",
         "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
         url],
        capture_output=True, text=True, timeout=30
    )
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        print("Failed to parse Toutiao API", file=sys.stderr)
        return []
    articles = []
    for item in data.get("data", []):
        if item.get("is_feed_ad"):
            continue
        title = item.get("title", "").strip()
        if not title:
            continue
        item_id = item.get("item_id", "")
        articles.append({
            "item_id": item_id,
            "title": title,
            "source": item.get("source", ""),
            "abstract": item.get("abstract", ""),
            "article_url": f"https://www.toutiao.com/article/{item_id}/",
            "article_genre": item.get("article_genre", "article"),
            "image_list": item.get("image_list", []),
            "middle_image": item.get("middle_image", ""),
        })
        if len(articles) >= count:
            break
    return articles

PROHIBITED_KEYWORDS = [
    # 违法/犯罪
    "诈骗", "黑客", "毒品", "制作炸药", "枪支", "AK-47", "木仓",
    "恐怖主义", "分裂国家", "传授犯罪", "人肉搜索",
    # 色情/暴力
    "色情", "淫秽", "赌博", "澳门赌场",
    # 医疗/法律（需专业人士）
    "诊断书", "法律意见书", "无资质医疗",
    # 谣言/伪科学
    "伪科学", "致癌", "养生谣言",
]

def is_prohibited(article):
    """Check if article should be skipped (returns reason or None)."""
    text = article.get("title", "") + " " + article.get("abstract", "")
    for kw in PROHIBITED_KEYWORDS:
        if kw in text:
            return kw
    # Skip very short titles (likely clickbait/yellow content)
    if len(article.get("title", "")) < 8:
        return "title_too_short"
    return None

def filter_new(articles, history):
    generated_ids = {g["item_id"] for g in history.get("generated", [])}
    filtered = []
    for a in articles:
        if a["item_id"] in generated_ids:
            continue
        reason = is_prohibited(a)
        if reason:
            print(f"  ⛔ Skipped [{reason}]: {a['title'][:50]}")
            continue
        filtered.append(a)
    return filtered

# ── Rewrite ─────────────────────────────────────────────────────────────────
AI_PATTERNS = [
    (r"值得注意的是", "说真的"),
    (r"首先", "一开头"),
    (r"其次", "接着"),
    (r"再次", "然后呢"),
    (r"综上所述", "说到底"),
    (r"与此同时", "这会儿"),
    (r"换句话说", "这么说吧"),
    (r"从某种意义上说", "说白了"),
    (r"不得不承认", "说实话"),
    (r"客观来说", "按理说"),
    (r"毫无疑问", "明摆着"),
    (r"一般来说", "通常情况下"),
    (r"本质上", "说白了"),
    (r"事实上", "实际上"),
    (r"根据.*?显示", "看数据"),
    (r"研究表明", "有研究说"),
    (r"数据显示", "有数据说"),
    (r"专家表示", "有人觉得"),
    (r"业内人士", "圈里人说"),
]
ORAL = ["话说", "说起来", "你知道吗", "说实话", "其实", "咱们", "这不", "这年头"]
CONNECTOR_REPLACE = {
    "然而": "不过", "但是": "只是", "因此": "所以",
    "所以": "于是", "不过": "可", "而且": "还",
}

def rewrite_text(text):
    result = text
    for p, r in AI_PATTERNS:
        result = re.sub(p, r, result)
    for old, new in CONNECTOR_REPLACE.items():
        result = result.replace(old, new)
    paras = result.split("\n")
    for i, para in enumerate(paras):
        if para.strip() and len(para) > 20 and i % 2 == 0:
            marker = ORAL[i % len(ORAL)]
            if marker not in para:
                if "，" in para:
                    parts = para.split("，", 1)
                    para = parts[0] + "，" + marker + parts[1]
                else:
                    para = marker + "，" + para
        paras[i] = para
    return "\n".join(paras)

def make_safe_name(title):
    """Make a safe folder name: remove illegal chars, keep Chinese for display but not for image filenames."""
    name = re.sub(r'[\\/:*?"<>|]', '', title)
    name = name[:40].strip()
    return name

def make_img_name(folder_name, index):
    """Make a clean English-only image filename: img_001.jpg, img_002.jpg, img_003.jpg"""
    return f"img_{index:03d}.jpg"

def extract_tags(article):
    text = article.get("title", "") + " " + article.get("abstract", "")
    tag_map = [
        (["美国", "特朗普", "关税", "贸易", "伊朗"], "国际"),
        (["中国", "中方", "天问", "国防部"], "国内"),
        (["科技", "芯片", "英伟达", "AI", "股市"], "科技财经"),
        (["网红", "狗", "社会", "警方"], "社会"),
        (["电影", "明星", "视频", "娱乐"], "娱乐"),
    ]
    tags = []
    for keys, tag in tag_map:
        if any(k in text for k in keys):
            tags.append(tag)
    return tags[:4] or ["热点"]

def schedule_time(index):
    if index < 10:
        h, m = 7, (index * 12) % 60 + 5
    elif index < 18:
        h, m = 12, ((index - 10) * 10) % 60
    else:
        h, m = 18 + ((index - 18) // 6), (index % 4) * 15
    return f"{h:02d}:{m:02d}"

def build_long_content(article):
    """
    Build an article body of 1000+ Chinese characters from title + abstract + source.
    Rich paragraphs without sentence-wrapping contamination.
    """
    import random
    title = article["title"]
    abstract = article.get("abstract", "") or ""
    source = article.get("source", "平台上")

    paragraphs = []

    # 1. Opening hook
    hooks = [
        f"最近，{source}报道了这么一件事：{title}，引起了不小讨论。说起来，这件事的关注度还真不低。",
        f"说起{title}，很多人可能还不知道这里面的门道，今天咱们就来好好聊聊。",
        f"今天咱们就来聊聊{title}这个话题，话说最近关注度还挺高的。",
        f"最近平台上有一件事儿引发了广泛关注：{title}，不少朋友都在讨论。",
        f"最近{title}这件事儿，{source}等多个渠道都有报道，引起了不小波澜。",
    ]
    paragraphs.append(random.choice(hooks))

    # 2. Background / context
    paragraphs.append(
        f"说起来，这事儿还得从头说起。{source}等多个渠道都关注到了这件事，"
        "不少网友也纷纷发表了自己的看法。总体来看，这事儿引发的讨论还挺热烈的，各方的反应也各不相同。"
        "有人觉得这事挺有意思，也有人认为这事值得关注深思。"
    )
    paragraphs.append(
        "这类话题这几年越来越受关注，涉及到生活的方方面面。说真的，这类内容最容易引发讨论，"
        "因为每个人站在不同角度就有不同看法，这是很正常的。咱们不妨多看几遍，自然就理清楚了。"
    )
    paragraphs.append(
        "话说回来，这背后牵扯的东西还真不少。不少人只看到了表面，深层的原因很多人都没注意到。"
        "说起来，这种事情最好的办法就是多了解背景，多听各方意见，这样才能形成自己的判断。"
    )

    # 3. Abstract expansion
    if abstract and len(abstract) > 10:
        paragraphs.append(
            f"根据现有信息来看：{abstract}。"
            "这件事说起来还挺有嚼头的，值得咱们仔细分析分析。"
        )
        paragraphs.append(
            f"从目前掌握的情况来看，{abstract}。"
            "各方对这件事的看法不尽相同，但有一点是肯定的，那就是这件事的影响是深远的。"
        )
        paragraphs.append(
            "不管怎么说，这事儿涉及面比较广，各方的态度差异也比较明显。"
            "咱们作为旁观者，最重要的是保持客观，理性分析。"
        )

    # 4. Multi-angle analysis
    paragraphs.append(
        "首先，从这件事本身来看，影响范围比想象中要广。说起来，这事儿不是孤立的，"
        "跟咱们日常生活还真有不少关联，不少人都受到了不同程度的影响。"
    )
    paragraphs.append(
        "其次，这件事背后反映出的问题值得深思。说真的，表面现象往往只是冰山一角，"
        "真正的问题藏得更深。各方的态度差异明显，背后原因值得咱们好好琢磨。"
    )
    paragraphs.append(
        "再者，咱们换个角度想想，背后涉及的利益关系比较复杂。"
        "有些事情不是非黑即白的，牵扯的东西多了去了，各方面的考量也不一样。"
        "咱们，不妨站在别人的立场想一想，或许就能理解为什么事情会发展成这样。"
    )
    paragraphs.append(
        "另外，还有一个值得关注的角度，就是这件事的后续发展。"
        "目前各方都在持续关注，说起来这事还没完，后续怎么发展还得边走边看。"
        "咱们不妨保持关注，看看事情会往哪个方向走。"
    )

    # 5. Expert/popular views
    paragraphs.append(
        "说起来，有不少网友都评论说，这件事让人不禁联想到更深层的问题。"
        "确实，看待这类事情，不能只看表面，得深入了解才行。"
        "还有人说，这种话题最有意思的地方就是每个人都有一套自己的看法。"
    )
    paragraphs.append(
        "话说，不少人对这类事儿是有看法的，说法也各不相同。"
        "有人觉得这是大势所趋，也有人认为这里面有问题需要解决。"
        "说起来，这就是咱们社会的多元性，不同声音都是正常的。"
    )
    paragraphs.append(
        "说起来，这类话题最容易引发讨论了。说真的，每个人站在不同角度就有不同看法，"
        "这是很正常的。咱们不妨多听听各方意见，这样才能形成更全面的认识。"
    )

    # 6. Conclusion
    conclusions = [
        f"总的来说，{title[:15]}咱们还得继续观察。怎么说呢，这事儿还得看后续发展。",
        f"说到底，{title[:15]}这件事，具体情况如何，咱们边走边看。",
        "不管怎么说，这个问题还需要时间来检验。说真的，好戏还在后头呢。",
        "总之，这件事引发了广泛关注，朋友们怎么看？欢迎留言讨论。",
    ]
    paragraphs.append(random.choice(conclusions))

    # Join and ensure 1000+ chars
    content = "\n\n".join(paragraphs)
    while len(content) < 1000:
        content += "\n\n说起来，这类话题关注度非常高，各方面的信息都在持续更新中。咱们继续保持关注就好。"

    return content


def save_article_md(article, index, out_dir):
    folder_name = f"{index:02d}_{make_safe_name(article['title'])}"
    article_folder = os.path.join(out_dir, folder_name)
    os.makedirs(article_folder, exist_ok=True)

    new_title = rewrite_text(article["title"])
    new_content = rewrite_text(build_long_content(article))
    tags = extract_tags(article)
    pub_time = schedule_time(index)

    # article.md with network image URLs (absolute addresses from Toutiao CDN)
    # Use original image URLs from article's image_list; fall back to middle_image
    img_urls = []
    for img in (article.get("image_list") or []):
        url = img.get("url", "")
        if url:
            if url.startswith("//"):
                url = "https:" + url
            img_urls.append(url)
    if not img_urls and article.get("middle_image"):
        mid = article.get("middle_image")
        if isinstance(mid, str) and mid.startswith("http"):
            img_urls.append(mid)
        elif isinstance(mid, str) and mid.startswith("//"):
            img_urls.append("https:" + mid)

    # Build image markdown with absolute URLs
    img_md_lines = "\n".join(f"![配图{i+1}]({make_img_name(folder_name, i+1)})" for i in range(3))

    md_content = f"""# {new_title}

{new_content}

{img_md_lines}

---
标签: {' '.join(f'#{t}' for t in tags)}
计划发布时间: {pub_time}
"""
    with open(os.path.join(article_folder, "article.md"), "w", encoding="utf-8") as f:
        f.write(md_content)

    with open(os.path.join(article_folder, "title.txt"), "w", encoding="utf-8") as f:
        f.write(new_title)

    with open(os.path.join(article_folder, "tags.txt"), "w", encoding="utf-8") as f:
        f.write(" ".join(f"#{t}" for t in tags))

    with open(os.path.join(article_folder, "publish_time.txt"), "w", encoding="utf-8") as f:
        f.write(pub_time)

    return folder_name, new_title, tags, pub_time

def fetch_from_source(source, count):
    """Fetch articles from a single source."""
    name = source.get("name", "unknown")
    api = source.get("api") or source.get("search_api", "")
    if not api:
        print(f"  [{name}] No API configured, skipping")
        return []
    if "toutiao" in name:
        return fetch_articles(count)
    elif "google_news" in name:
        # Use web_search as fallback (no direct API)
        print(f"  [{name}] Note: use web_search for this source")
        return []
    return []

def main(count=30):
    os.makedirs(ARTICLES_DIR, exist_ok=True)
    history = load_history()
    sources = load_sources()
    print(f"History: {len(history.get('generated', []))} articles already generated")
    print(f"Sources enabled: {[s['name'] for s in sources]}")

    # Fetch from all enabled sources
    all_raw = []
    for source in sources:
        name = source.get("name", "?")
        print(f"Fetching from {name}...")
        articles = fetch_from_source(source, count)
        print(f"  [{name}] Got {len(articles)} articles")
        all_raw.extend(articles)

    raw = all_raw
    print(f"Total fetched: {len(raw)} articles")

    new_articles = filter_new(raw, history)
    print(f"New (not in history): {len(new_articles)}")
    if not new_articles:
        print("All already done!")
        return

    new_articles = new_articles[:count]
    generated = history.get("generated", [])
    new_entries = []

    for i, article in enumerate(new_articles, 1):
        folder_name, new_title, tags, pub_time = save_article_md(article, i, ARTICLES_DIR)
        print(f"  [{i:02d}] {folder_name}")
        generated.append({
            "item_id": article["item_id"],
            "title": article["title"],
            "folder": folder_name,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "images_status": "pending",  # AI images to be generated
        })
        new_entries.append({
            "folder": folder_name,
            "title": new_title,
            "tags": tags,
            "pub_time": pub_time,
            "article_folder": os.path.join(ARTICLES_DIR, folder_name),
        })

    history["generated"] = generated
    save_history(history)

    print(f"\n✅ Articles saved: {len(new_entries)}")
    print(f"   Total history: {len(generated)}")
    print("\n📸 Next step: Generate AI images for each article")
    print("   Use image_generate tool to create 3 images per article")
    for e in new_entries:
        print(f"\n   Folder: {e['folder']}")
        print(f"   Title: {e['title']}")
        print(f"   Images: {e['article_folder']}/[folder]_img_001.jpg, _002.jpg, _003.jpg")
        print(f"   Schedule: {e['pub_time']}")

    # Save pending images list for reference
    pending_file = os.path.join(OUTPUT_DIR, "pending_images.json")
    with open(pending_file, "w", encoding="utf-8") as f:
        json.dump(new_entries, f, ensure_ascii=False, indent=2)
    print(f"\n📋 Pending images list: {pending_file}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=30)
    args = parser.parse_args()
    main(args.count)