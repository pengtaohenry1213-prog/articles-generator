#!/usr/bin/env python3
"""Fetch articles from Toutiao API."""
import json, sys, subprocess, time, os

def fetch_toutiao_articles(count=30):
    """Fetch top articles from Toutiao."""
    url = "https://www.toutiao.com/api/pc/feed/?max_behot_time=0&category=__all__&tab_name=推荐"
    
    result = subprocess.run(
        ["curl", "-s", "-A", "Mozilla/5.0", url],
        capture_output=True, text=True, timeout=30
    )
    
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        print("Failed to parse JSON", file=sys.stderr)
        return []
    
    articles = []
    for item in data.get("data", []):
        if item.get("is_feed_ad"):
            continue
        title = item.get("title", "").strip()
        if not title:
            continue
        article = {
            "title": title,
            "source": item.get("source", ""),
            "abstract": item.get("abstract", ""),
            "item_id": item.get("item_id", ""),
            "article_url": f"https://www.toutiao.com/article/{item.get('item_id', '')}/",
            "article_genre": item.get("article_genre", "article"),
            "comments_count": item.get("comments_count", 0),
        }
        articles.append(article)
        if len(articles) >= count:
            break
    
    return articles[:count]

def save_articles(articles, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(articles)} articles to {output_path}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--output", default="/tmp/toutiao_articles.json")
    args = parser.parse_args()
    
    articles = fetch_toutiao_articles(args.count)
    print(f"Fetched {len(articles)} articles")
    save_articles(articles, args.output)
    
    for a in articles:
        print(f"  - [{a['source']}] {a['title']}")