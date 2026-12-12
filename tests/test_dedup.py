"""Tests for exact/near deduplication and keyword filtering."""

import unittest

from flashdedup import (
    deduplicate,
    deduplicate_with_report,
    filter_by_keywords,
    jaccard_similarity,
    similarity,
)


def titles(items):
    return [item["title"] for item in items]


class ExactDedupTests(unittest.TestCase):
    def test_punctuation_only_difference_is_duplicate(self):
        items = [
            {"title": "央行开展逆回购操作，维护流动性合理充裕"},
            {"title": "央行开展逆回购操作 维护流动性合理充裕！"},
            {"title": "港股恒生指数收盘上涨"},
        ]
        self.assertEqual(
            titles(deduplicate(items)),
            ["央行开展逆回购操作，维护流动性合理充裕", "港股恒生指数收盘上涨"],
        )

    def test_case_and_full_width_difference_is_duplicate(self):
        items = [
            {"title": "NVDA shares rise 3.5%"},
            {"title": "ｎｖｄａ shares rise ３．５％"},
        ]
        self.assertEqual(len(deduplicate(items)), 1)

    def test_threshold_one_removes_exact_only(self):
        items = [
            {"title": "央行今日开展逆回购操作，维护流动性合理充裕"},
            {"title": "央行今日开展逆回购操作，维护市场流动性合理充裕"},
        ]
        self.assertEqual(len(deduplicate(items, threshold=1.0)), 2)
        self.assertEqual(len(deduplicate(items)), 1)

    def test_input_order_preserved(self):
        items = [{"title": t} for t in ("甲新闻一", "乙新闻二", "甲新闻一", "丙新闻三")]
        self.assertEqual(titles(deduplicate(items)), ["甲新闻一", "乙新闻二", "丙新闻三"])

    def test_keep_last(self):
        items = [
            {"title": "恒生指数收盘上涨", "source": "first"},
            {"title": "恒生指数收盘上涨！", "source": "last"},
        ]
        kept = deduplicate(items, keep="last")
        self.assertEqual([item["source"] for item in kept], ["last"])

    def test_items_without_text_are_kept(self):
        items = [{"url": "https://example.com/1"}, {"url": "https://example.com/2"}]
        self.assertEqual(len(deduplicate(items)), 2)

    def test_custom_fields(self):
        items = [
            {"headline": "比特币价格突破关键阻力位", "title": "无关标题甲"},
            {"headline": "比特币价格突破关键阻力位！", "title": "无关标题乙"},
        ]
        self.assertEqual(len(deduplicate(items, fields=("headline",))), 1)

    def test_text_field_used_when_title_missing(self):
        items = [
            {"text": "油价下跌，库存增幅超预期"},
            {"title": "油价下跌 库存增幅超预期"},
        ]
        self.assertEqual(len(deduplicate(items)), 1)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            deduplicate([], threshold=1.5)
        with self.assertRaises(ValueError):
            deduplicate([], keep="middle")


class NearDedupTests(unittest.TestCase):
    def test_chinese_near_duplicate_small_insertion(self):
        items = [
            {"title": "央行今日开展七天期逆回购操作，维护流动性合理充裕"},
            {"title": "央行今日开展七天期逆回购操作，维护市场流动性合理充裕"},
        ]
        self.assertEqual(len(deduplicate(items)), 1)

    def test_english_near_duplicate(self):
        items = [
            {"title": "Nvidia unveils next generation AI chip as shares rise in premarket trading"},
            {"title": "Nvidia unveils next-generation AI chip, shares rise in premarket"},
        ]
        self.assertEqual(len(deduplicate(items)), 1)

    def test_similar_but_different_story_is_kept(self):
        # Same opening, opposite outcome: must not be merged at the
        # default threshold.
        items = [
            {"title": "英伟达发布新一代芯片，股价盘前上涨"},
            {"title": "英伟达发布新一代芯片，股价盘后下跌"},
        ]
        self.assertEqual(len(deduplicate(items)), 2)

    def test_unrelated_items_are_kept(self):
        items = [
            {"title": "央行开展逆回购操作维护流动性"},
            {"title": "比特币价格突破关键阻力位"},
            {"title": "Oil prices fall after inventory report"},
        ]
        self.assertEqual(len(deduplicate(items)), 3)

    def test_similarity_scores(self):
        self.assertEqual(similarity("港股上涨", "港股上涨！"), 1.0)
        self.assertEqual(similarity("港股上涨", "油价下跌"), 0.0)
        score = similarity(
            "央行今日开展逆回购操作维护流动性",
            "央行今日开展逆回购操作维护市场流动性",
        )
        self.assertGreater(score, 0.75)
        self.assertLess(score, 1.0)

    def test_jaccard_edge_cases(self):
        self.assertEqual(jaccard_similarity([], []), 1.0)
        self.assertEqual(jaccard_similarity(["a"], []), 0.0)
        self.assertAlmostEqual(jaccard_similarity(["a", "b"], ["b", "c"]), 1 / 3)


class KeywordFilterTests(unittest.TestCase):
    ITEMS = [
        {"title": "英伟达发布新一代 AI 芯片"},
        {"title": "港股恒生指数收盘上涨"},
        {"title": "比特币价格突破关键阻力位"},
        {"title": "芯片板块广告推广活动开启"},
    ]

    def test_include_keyword(self):
        kept = filter_by_keywords(self.ITEMS, include=["芯片"])
        self.assertEqual(len(kept), 2)

    def test_include_is_case_insensitive(self):
        kept = filter_by_keywords(self.ITEMS, include=["ai"])
        self.assertEqual(titles(kept), ["英伟达发布新一代 AI 芯片"])

    def test_exclude_keyword(self):
        kept = filter_by_keywords(self.ITEMS, exclude=["广告"])
        self.assertEqual(len(kept), 3)

    def test_include_and_exclude_combined_in_deduplicate(self):
        kept = deduplicate(
            self.ITEMS, include_keywords=["芯片"], exclude_keywords=["广告"]
        )
        self.assertEqual(titles(kept), ["英伟达发布新一代 AI 芯片"])

    def test_report_counts(self):
        items = self.ITEMS + [{"title": "英伟达发布新一代 AI 芯片！"}]
        report = deduplicate_with_report(items, exclude_keywords=["广告"])
        self.assertEqual(report.total, 5)
        self.assertEqual(len(report.kept), 3)
        self.assertEqual(len(report.duplicates), 1)
        self.assertEqual(len(report.filtered), 1)


if __name__ == "__main__":
    unittest.main()
