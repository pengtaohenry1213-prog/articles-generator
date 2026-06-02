#!/usr/bin/env python3
"""
文章去重检查脚本
支持生成前（素材层面）和生成后（成品层面）的重复/相似句子和段落检测
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from typing import List, Dict, Any, Tuple


def load_history(history_path: str) -> List[Dict]:
    """加载历史文章记录"""
    if not os.path.exists(history_path):
        return []
    try:
        with open(history_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data.get('generated', [])
    except (json.JSONDecodeError, IOError):
        return []


def load_article(file_path: str) -> str:
    """加载文章内容"""
    if not os.path.exists(file_path):
        print(f"警告：文件不存在 {file_path}", file=sys.stderr)
        return ""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except IOError as e:
        print(f"警告：读取文件失败 {file_path}: {e}", file=sys.stderr)
        return ""


def split_sentences(text: str) -> List[str]:
    """将文本分割为句子"""
    # 按常见标点分割句子
    sentences = re.split(r'[。！？；\n]+', text)
    # 过滤空句子和过短的句子
    return [s.strip() for s in sentences if len(s.strip()) >= 5]


def split_paragraphs(text: str) -> List[str]:
    """将文本分割为段落"""
    paragraphs = re.split(r'\n\s*\n', text)
    return [p.strip() for p in paragraphs if len(p.strip()) >= 10]


def compute_similarity(text1: str, text2: str) -> float:
    """
    计算两段文本的相似度（简单词袋模型）
    返回0-1之间的相似度分数
    """
    if not text1 or not text2:
        return 0.0

    # 预处理：转小写，提取词汇
    words1 = set(re.findall(r'[\u4e00-\u9fa5a-zA-Z0-9]+', text1.lower()))
    words2 = set(re.findall(r'[\u4e00-\u9fa5a-zA-Z0-9]+', text2.lower()))

    if not words1 or not words2:
        return 0.0

    # Jaccard相似度
    intersection = words1 & words2
    union = words1 | words2

    return len(intersection) / len(union) if union else 0.0


def check_exact_duplication(sentences: List[str]) -> List[Dict]:
    """检查完全重复的句子"""
    seen = {}
    duplicates = []

    for i, sent in enumerate(sentences):
        # 标准化：去除空白字符
        normalized = re.sub(r'\s+', '', sent)

        if normalized in seen:
            duplicates.append({
                'text': sent,
                'match_source': f'本文第{seen[normalized]+1}句',
                'similarity': 1.0,
                'action': 'delete',
                'index': i
            })
        else:
            seen[normalized] = i

    return duplicates


def check_paragraph_similarity(paragraphs: List[str], threshold: float = 0.8) -> List[Dict]:
    """检查段落级相似重复"""
    duplicates = []

    for i in range(len(paragraphs)):
        for j in range(i + 1, len(paragraphs)):
            sim = compute_similarity(paragraphs[i], paragraphs[j])
            if sim >= threshold:
                duplicates.append({
                    'text': paragraphs[j][:100] + '...' if len(paragraphs[j]) > 100 else paragraphs[j],
                    'match_source': f'本文第{i+1}段',
                    'similarity': round(sim, 2),
                    'action': 'merge' if sim >= 0.9 else 'rewrite',
                    'index': j
                })

    return duplicates


def check_history_similarity(current_text: str, history_articles: List[Dict],
                               article_dir: str, threshold: float = 0.7) -> List[Dict]:
    """检查与历史文章的相似度"""
    duplicates = []
    current_sents = split_sentences(current_text)

    for article in history_articles:
        article_title = article.get('title', '未知标题')
        article_date = article.get('date', '')
        item_id = article.get('item_id', '')

        # 尝试加载历史文章内容
        history_content = ""
        if article_dir:
            # 尝试在文章目录中查找
            possible_paths = [
                os.path.join(article_dir, f"{item_id}.txt"),
                os.path.join(article_dir, f"{article_title}.txt"),
                os.path.join(article_dir, "content.txt"),
            ]
            for path in possible_paths:
                if os.path.exists(path):
                    history_content = load_article(path)
                    break

        if not history_content:
            continue

        history_sents = split_sentences(history_content)

        # 句子级比对
        for cs in current_sents:
            for hs in history_sents:
                if len(cs) < 5 or len(hs) < 5:
                    continue
                sim = compute_similarity(cs, hs)
                if sim >= threshold:
                    duplicates.append({
                        'text': cs[:80] + '...' if len(cs) > 80 else cs,
                        'match_source': f'历史文章《{article_title}》({article_date})',
                        'similarity': round(sim, 2),
                        'action': 'skip' if sim >= 0.8 else 'rewrite',
                        'index': -1
                    })
                    break  # 每个当前句子只记录一个最相似的历史匹配

    return duplicates


def check_semantic_repetition(sentences: List[str], threshold: float = 0.5) -> List[Dict]:
    """检查语义级重复（不同措辞表达相同意思）"""
    duplicates = []
    n = len(sentences)

    for i in range(n):
        for j in range(i + 1, min(i + 5, n)):  # 只检查相邻5句内
            sim = compute_similarity(sentences[i], sentences[j])
            if sim >= threshold:
                duplicates.append({
                    'text': sentences[j][:80] + '...' if len(sentences[j]) > 80 else sentences[j],
                    'match_source': f'本文第{i+1}句（相邻句子语义重复）',
                    'similarity': round(sim, 2),
                    'action': 'rewrite',
                    'index': j
                })

    return duplicates


def generate_report(article_id: str, stage: str, duplicates: List[Dict],
                    output_path: str = None) -> Dict:
    """生成去重检查报告"""
    report = {
        'article_id': article_id,
        'checks': [{
            'stage': stage,
            'duplicates': duplicates,
            'total_duplicates': len(duplicates),
            'has_critical': any(d['similarity'] >= 0.8 for d in duplicates)
        }]
    }

    if output_path:
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            print(f"去重报告已保存: {output_path}")
        except IOError as e:
            print(f"警告：保存报告失败 {output_path}: {e}", file=sys.stderr)

    return report


def print_report_summary(report: Dict):
    """打印报告摘要"""
    check = report['checks'][0]
    print(f"\n{'='*50}")
    print(f"文章去重检查报告: {report['article_id']}")
    print(f"检查阶段: {check['stage']}")
    print(f"发现重复项: {check['total_duplicates']} 个")

    if check['duplicates']:
        print(f"\n严重程度分布:")
        critical = sum(1 for d in check['duplicates'] if d['similarity'] >= 0.8)
        warning = sum(1 for d in check['duplicates'] if 0.5 <= d['similarity'] < 0.8)
        print(f"  🔴 严重(≥0.8): {critical} 个")
        print(f"  🟡 警告(0.5-0.8): {warning} 个")

        print(f"\n重复详情:")
        for i, dup in enumerate(check['duplicates'][:10], 1):  # 最多显示10条
            action_icon = {'skip': '⏭', 'rewrite': '✏️', 'merge': '🔗', 'delete': '🗑'}.get(dup['action'], '❓')
            print(f"  {i}. [{action_icon}] 相似度:{dup['similarity']} | 来源:{dup['match_source']}")
            print(f"     内容: {dup['text'][:60]}...")
    else:
        print("✅ 未发现重复，内容检查通过！")

    print(f"{'='*50}\n")


def main():
    parser = argparse.ArgumentParser(description='文章去重检查工具')
    parser.add_argument('--input', required=True, help='待检查的文章文件路径或目录')
    parser.add_argument('--history', help='历史文章记录文件 (history.json)')
    parser.add_argument('--article_dir', help='历史文章内容目录（与history.json配合使用）')
    parser.add_argument('--output', help='去重报告输出路径 (JSON格式)')
    parser.add_argument('--threshold', type=float, default=0.7,
                        help='相似度阈值 (默认0.7，≥0.8为严重)')
    parser.add_argument('--article_id', default='unknown',
                        help='文章唯一标识符（用于报告）')
    parser.add_argument('--stage', choices=['before_generation', 'after_generation'],
                        default='after_generation',
                        help='检查阶段：生成前(素材)或生成后(成品)')

    args = parser.parse_args()

    # 加载待检查内容
    if os.path.isdir(args.input):
        # 如果是目录，读取目录下所有txt/md文件拼接
        content_parts = []
        for fname in ['content.txt', 'article.md', 'content.md']:
            fpath = os.path.join(args.input, fname)
            if os.path.exists(fpath):
                content_parts.append(load_article(fpath))
        current_text = '\n'.join(content_parts)
    else:
        current_text = load_article(args.input)

    if not current_text.strip():
        print("错误：无法加载文章内容", file=sys.stderr)
        sys.exit(1)

    print(f"已加载文章内容，共 {len(current_text)} 字符")

    all_duplicates = []

    # 分割句子和段落
    sentences = split_sentences(current_text)
    paragraphs = split_paragraphs(current_text)

    print(f"分解为 {len(sentences)} 个句子，{len(paragraphs)} 个段落")

    # 1. 检查完全重复的句子
    exact_dups = check_exact_duplication(sentences)
    all_duplicates.extend(exact_dups)
    if exact_dups:
        print(f"发现 {len(exact_dups)} 个完全重复的句子")

    # 2. 检查段落级相似
    para_dups = check_paragraph_similarity(paragraphs, threshold=0.8)
    all_duplicates.extend(para_dups)
    if para_dups:
        print(f"发现 {len(para_dups)} 个相似段落")

    # 3. 检查语义级重复（相邻句子）
    semantic_dups = check_semantic_repetition(sentences, threshold=0.5)
    all_duplicates.extend(semantic_dups)
    if semantic_dups:
        print(f"发现 {len(semantic_dups)} 处语义重复")

    # 4. 与历史文章比对
    if args.history:
        history_articles = load_history(args.history)
        if history_articles:
            print(f"正在与 {len(history_articles)} 篇历史文章比对...")
            history_dups = check_history_similarity(
                current_text, history_articles,
                args.article_dir or '',
                threshold=args.threshold
            )
            all_duplicates.extend(history_dups)
            if history_dups:
                print(f"发现 {len(history_dups)} 处与历史文章相似")

    # 生成报告
    report = generate_report(
        args.article_id,
        args.stage,
        all_duplicates,
        args.output
    )

    # 打印摘要
    print_report_summary(report)

    # 返回退出码：有严重重复时返回1
    has_critical = any(d['similarity'] >= 0.8 for d in all_duplicates)
    sys.exit(1 if has_critical else 0)


if __name__ == '__main__':
    main()