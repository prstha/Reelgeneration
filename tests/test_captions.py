from reelgen import captions, config
from reelgen.captions import Word, build_ass, group_words, proportional_timings


def _words(text, start=0.0, step=0.3):
    out = []
    for i, tok in enumerate(text.split()):
        out.append(Word(tok, start + i * step, start + i * step + 0.25, tok.endswith(".")))
    out[-1].sentence_end = True
    return out


def test_groups_are_two_or_three_words_and_respect_sentences():
    ws = _words("Your brain crushes ancient history into one blurry box. That blur warps time.")
    groups = group_words(ws)
    assert all(2 <= len(g) <= 3 for g in groups), [[w.text for w in g] for g in groups]
    # no group straddles the sentence boundary
    for g in groups:
        assert not any(w.sentence_end for w in g[:-1])


def test_four_word_run_splits_two_two():
    groups = group_words(_words("one two three four."))
    assert [len(g) for g in groups] == [2, 2]


def test_proportional_timings_cover_range():
    ws = proportional_timings(["a", "bbbb", "cc"], 1.0, 3.0)
    assert ws[0].start == 1.0 and abs(ws[-1].end - 3.0) < 1e-9
    assert ws[1].end - ws[1].start > ws[0].end - ws[0].start


def test_ass_has_spec_style_and_highlight():
    ass = build_ass(_words("Cleopatra lived closer to iPhones than pyramids."), 3.0)
    assert f"PlayResX: {config.WIDTH}" in ass and f"PlayResY: {config.HEIGHT}" in ass
    style = next(l for l in ass.splitlines() if l.startswith("Style: Reel"))
    fields = style.split(",")
    assert fields[1] == "Montserrat ExtraBold" and fields[2] == "82"
    assert fields[3] == "&H00FFFFFF"
    assert fields[16:22] == ["6", "3", "2", "80", "80", "520"]
    dialogues = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
    assert len(dialogues) == 7  # one event per active word
    assert "{\\c&H38B6FF&}CLEOPATRA" in dialogues[0]
    assert dialogues[-1].endswith("{\\c&H38B6FF&}PYRAMIDS")


def test_ass_timestamps_format():
    assert captions._ts(65.5) == "0:01:05.50"


def test_align_handles_whisper_splitting_a_word():
    from types import SimpleNamespace as W
    tokens = "Cleopatra lived closer to iPhones than pyramids.".split()
    heard = [W(word=w, start=s, end=s + 0.2) for w, s in
             [("Cleopatra", 0.0), ("lived", 0.5), ("closer", 0.9), ("to", 1.2),
              ("i", 1.4), ("phones", 1.6), ("than", 2.0), ("pyramids.", 2.3)]]
    words = captions._align(tokens, heard, 10.0, 3.0)
    assert [w.text for w in words] == tokens
    assert words[0].start == 10.0 and words[5].start == 12.0
    assert words[3].end <= words[4].start <= words[5].start  # iPhones interpolated in the gap
