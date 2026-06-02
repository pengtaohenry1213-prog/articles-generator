#!/usr/bin/env python3
"""Rewrite articles to remove AI writing patterns."""
import re, json, sys, os

# AI pattern replacements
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

ORAL_MARKERS = ["话说", "说起来", "你知道吗", "说实话", "其实", "咱们", "咱们说", "这不", "这年头", "你别说", "真别说"]

CONNECTOR_REPLACE = {
    "然而": "不过",
    "但是": "只是",
    "因此": "所以",
    "所以": "于是",
    "不过": "可",
    "而且": "还",
    "并且": "还有",
}

def rewrite_text(text):
    """Rewrite text to remove AI patterns and add oral style."""
    result = text
    
    # Replace AI patterns
    for pattern, replacement in AI_PATTERNS:
        result = re.sub(pattern, replacement, result)
    
    # Replace connectors
    for old, new in CONNECTOR_REPLACE.items():
        result = result.replace(old, new)
    
    # Add oral markers randomly (roughly 1 per 2 paragraphs)
    paragraphs = result.split("\n")
    for i, para in enumerate(paragraphs):
        if para.strip() and len(para) > 20 and i % 2 == 0:
            marker = ORAL_MARKERS[i % len(ORAL_MARKERS)]
            if marker not in para:
                # Add at beginning or after first comma
                if "，" in para:
                    parts = para.split("，", 1)
                    para = parts[0] + "，" + marker + parts[1]
                else:
                    para = marker + "，" + para
        paragraphs[i] = para
    
    result = "\n".join(paragraphs)
    
    # Add some sentence breaks for readability
    result = re.sub(r"，([^，]{8,20})，", r"，\1，", result)
    
    # Add short exclamatory sentences
    if len(result) > 200 and "。" in result:
        parts = result.rsplit("。", 1)
        if len(parts[0]) > 100:
            result = parts[0] + "。" + f" {ORAL_MARKERS[0]}，确实是这样！" + "。" + parts[1] if len(parts) > 1 else result
    
    return result

def rewrite_article(article):
    """Rewrite a single article."""
    new_article = article.copy()
    new_article["title"] = rewrite_text(article.get("title", ""))
    new_article["content"] = rewrite_text(article.get("content", article.get("abstract", "")))
    new_article["rewritten"] = True
    return new_article

def process_articles(input_path, output_dir):
    """Process articles from JSON file."""
    with open(input_path, encoding="utf-8") as f:
        articles = json.load(f)
    
    os.makedirs(output_dir, exist_ok=True)
    
    for i, article in enumerate(articles):
        rewritten = rewrite_article(article)
        out_path = os.path.join(output_dir, f"article_{i+1:02d}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(rewritten, f, ensure_ascii=False, indent=2)
        print(f"Rewritten: {rewritten['title'][:40]}...")
    
    print(f"\nProcessed {len(articles)} articles -> {output_dir}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", default="/tmp/rewritten/")
    args = parser.parse_args()
    
    process_articles(args.input, args.output)