"""Regression checks for partitioning one TTS recording across storyboard cues."""
from types import SimpleNamespace

from workshop import narration


def test_adjacent_cues_share_one_word_boundary(monkeypatch):
    parts = [
        ("Tìm", 0, .25), ("kiếm", .25, .46),
        ("môi", .46, .63), ("trường", .63, .9),
    ]
    segment = SimpleNamespace(words=[
        SimpleNamespace(word=word, start=start, end=end) for word,start,end in parts
    ])
    monkeypatch.setattr(narration, "speech_model", lambda: SimpleNamespace(
        transcribe=lambda *args, **kwargs: ([segment],None)
    ))
    assert narration.align("unused.wav", ["Tìm kiếm", "môi trường"]) == [
        (0,.46,1.0), (.46,.97,1.0)
    ]


def test_unmatched_word_at_cue_edge_has_one_owner(monkeypatch):
    parts = [
        ("Học", 0, .22), ("phí", .22, .41), ("hoạch", .41, .61),
        ("cho", .61, .8), ("tương", .8, 1), ("lai", 1, 1.2),
    ]
    segment = SimpleNamespace(words=[
        SimpleNamespace(word=word,start=start,end=end) for word,start,end in parts
    ])
    monkeypatch.setattr(narration, "speech_model", lambda: SimpleNamespace(
        transcribe=lambda *args, **kwargs: ([segment],None)
    ))
    first,second = narration.align("unused.wav", ["Học phí hợp", "cho tương lai"])
    assert first[1] == second[0] == .61
