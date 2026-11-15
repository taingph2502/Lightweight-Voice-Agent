import numpy as np

from eval.metrics import contains, difference, edit_distance, spoken_terms, summary, term_counts, wer_counts


def test_wer_counts():
    assert edit_distance("a b c".split(), "a x c d".split()) == 2
    assert edit_distance([], ["a"]) == 1
    # Dấu câu, chữ hoa và cách viết số không bị tính là lỗi.
    assert wer_counts(["Có 25 người, đúng không?"], ["có hai mươi lăm người đúng không"])[0, 0] == 0


def test_terms_must_match_whole_words():
    assert contains(["viêm", "gan", "b"], ["gan", "b"])
    assert not contains(["herpesvirus"], ["herpes"])
    assert term_counts([["Herpes", "gan B"]], ["nhiễm herpes và viêm gan"]).tolist() == [[1, 2]]


def test_label_missing_from_reference_is_not_scored():
    assert spoken_terms("peptit giàu proline", ["peptit", "prolin"]) == ["peptit"]


def test_bootstrap():
    good, bad = np.array([[0, 10], [1, 10]] * 50), np.array([[2, 10], [3, 10]] * 50)
    s = summary(good)
    assert s["low"] < s["value"] == 5 < s["high"]
    d = difference(bad, good)
    assert np.isclose(d["value"], 20) and d["low"] > 0
    same = difference(good, good)
    assert same["low"] == same["high"] == 0  # cùng mẫu ở hai bên
