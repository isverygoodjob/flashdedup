"""Tests for text normalisation and tokenisation."""

import unittest

from flashdedup import normalize_text, shingles, tokenize


class NormalizeTextTests(unittest.TestCase):
    def test_chinese_punctuation_becomes_space(self):
        self.assertEqual(
            normalize_text("央行开展逆回购操作，维护流动性。"),
            "央行开展逆回购操作 维护流动性",
        )

    def test_english_punctuation_and_case(self):
        self.assertEqual(
            normalize_text("Nvidia (NVDA) Shares Rise!"),
            "nvidia nvda shares rise",
        )

    def test_full_width_folds_to_half_width(self):
        self.assertEqual(normalize_text("ＮＶＤＡ涨幅３．５％"), "nvda涨幅3.5%")
        self.assertEqual(normalize_text("代码：５１０３００"), "代码 510300")

    def test_whitespace_collapses_and_trims(self):
        self.assertEqual(normalize_text("  港股\t恒生指数\n 收盘  "), "港股 恒生指数 收盘")

    def test_decimal_point_between_digits_is_kept(self):
        self.assertEqual(normalize_text("上涨3.5%"), "上涨3.5%")
        # A full stop ending a sentence is still punctuation.
        self.assertEqual(normalize_text("Shares rose. Trading halted."), "shares rose trading halted")

    def test_zero_width_characters_removed(self):
        self.assertEqual(normalize_text("英伟\u200b达\ufeff发布"), "英伟达发布")

    def test_book_title_and_bracket_punctuation(self):
        self.assertEqual(
            normalize_text("《快讯》【更新】恒生指数上涨"),
            "快讯 更新 恒生指数上涨",
        )

    def test_empty_and_punctuation_only(self):
        self.assertEqual(normalize_text(""), "")
        self.assertEqual(normalize_text("，。！？"), "")

    def test_rejects_non_string(self):
        with self.assertRaises(TypeError):
            normalize_text(123)  # type: ignore[arg-type]


class TokenizeTests(unittest.TestCase):
    def test_chinese_characters_are_single_tokens(self):
        self.assertEqual(
            tokenize("英伟达发布芯片"),
            ["英", "伟", "达", "发", "布", "芯", "片"],
        )

    def test_mixed_chinese_english_and_numbers(self):
        self.assertEqual(
            tokenize("英伟达 NVDA 上涨 3.5%"),
            ["英", "伟", "达", "nvda", "上", "涨", "3.5"],
        )

    def test_english_words_stay_whole(self):
        self.assertEqual(
            tokenize("Oil prices fall"),
            ["oil", "prices", "fall"],
        )

    def test_shingles_contain_unigrams_and_pairs(self):
        result = shingles("港股上涨")
        self.assertIn("港", result)
        self.assertIn("港 股", result)
        self.assertIn("上 涨", result)
        # 4 unigrams + 3 adjacent pairs.
        self.assertEqual(len(result), 7)

    def test_shingles_of_empty_text(self):
        self.assertEqual(shingles("，。"), frozenset())


if __name__ == "__main__":
    unittest.main()
