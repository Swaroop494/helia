from grades import average, letter, passed


def test_average():
    assert average([40, 60]) == 50


def test_letter():
    assert letter(90) == "A"


def test_passed():
    assert passed([70, 80])
