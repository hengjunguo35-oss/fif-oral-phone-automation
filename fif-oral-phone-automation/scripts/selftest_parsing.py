#!/usr/bin/env python3
"""Offline self-test for the UI visibility / cloze matching fixes (2026-12-25).

Run from the scripts directory:  python selftest_parsing.py
No phone or network needed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fif_roleplay as rp
import fif_ui as ui


def _xml(*nodes: tuple[str, str]) -> str:
    """Build a minimal hierarchy.  node = (text_or_empty, bounds)."""
    parts = []
    for text, bounds in nodes:
        parts.append(
            f'<node text="{text}" resource-id="com.fifedu.tsdx:id/tv_content" '
            f'bounds="{bounds}" clickable="false" class="android.widget.TextView" />'
        )
    return '<hierarchy rotation="0">' + "".join(parts) + "</hierarchy>"


def test_visible_filter() -> None:
    # 谈论选举: 上一句残留在最顶端，只有 16px 高（不可见旧气泡）。
    xml = _xml(
        ("Haven't you kept up with the issues?", "[192,240][1032,256]"),
        ("I've seen the ads, but I'm not up on what's going on.", "[48,316][888,524]"),
        ("You should be, you know. This is an important election.", "[192,584][1032,792]"),
    )
    assert len(ui.content_texts(xml)) == 3, "content_texts should still see all nodes"
    vis = ui.visible_content_texts(xml)
    assert vis == [
        "I've seen the ads, but I'm not up on what's going on.",
        "You should be, you know. This is an important election.",
    ], vis


def _wave_xml(*, with_wave: bool) -> str:
    base = (
        '<hierarchy rotation="0">'
        '<node text="I will." resource-id="com.fifedu.tsdx:id/tv_content" '
        'bounds="[48,270][888,415]" clickable="false" />'
        '<node text="点击波纹结束录音" resource-id="com.fifedu.tsdx:id/tv_info" '
        'bounds="[396,1848][684,1897]" clickable="false" />'
    )
    if with_wave:
        base += (
            '<node text="" resource-id="com.fifedu.tsdx:id/av_anim" '
            'bounds="[0,1590][1080,1830]" clickable="true" />'
        )
    return base + "</hierarchy>"


def test_wave_readiness() -> None:
    assert "点击波纹结束录音" in _wave_xml(with_wave=False)
    assert not ui.is_wave_ready(_wave_xml(with_wave=False))
    assert not ui.is_recording(_wave_xml(with_wave=False))
    assert ui.is_wave_ready(_wave_xml(with_wave=True))
    assert ui.is_recording(_wave_xml(with_wave=True))


def test_cloze_matching() -> None:
    assert rp.bubble_match_score(
        "It was wonderful! I went on vacation with my parents. We went to Japan for two weeks.",
        "It was wonderful! I ____ ____ ____ ____ ____ ____(跟我父母去度假了) . "
        "We went to Japan ____ ____ ____(待了两个星期) .",
    ) == 0
    # 两个句子都含 go；空位数量把答案锁定到 "Go for it!" (index 12, not 9)
    sentences = [
        "Then let's go there together. Do you know what clubs you want to join?",
        "Go for it!",
    ]
    browser = "Go ____ ____!(加油！)"
    candidates = rp._bubble_candidates(browser, sentences)
    assert candidates[0] == 1, candidates  # best first; the other one is a weak tie
    # 弯引号与直引号应等价
    assert rp.bubble_match_score("I can't hear you.", "I can\u2019t hear you.") == 0


def test_translation_fallback() -> None:
    trans = ["喂？", "嗨，多利丝。我是汤姆。", "哦，嗨，汤姆。"]
    assert rp.translation_match("____?(喂？)", trans, set()) == 0
    assert rp.translation_match("____?(喂？)", trans, {0}) is None
    assert rp.translation_match("____?(喂？)", None, set()) is None


if __name__ == "__main__":
    for fn in (
        test_visible_filter,
        test_wave_readiness,
        test_cloze_matching,
        test_translation_fallback,
    ):
        fn()
        print("PASS", fn.__name__)
    print("all selftests passed")
