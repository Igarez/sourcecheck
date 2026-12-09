from sourcecheck.normalize import normalize, split_elisions


def test_typographic_quotes_and_dashes_count_as_plain():
    assert normalize("“Es un orgullo” — dijo") == normalize('"Es un orgullo" - dijo')
    assert normalize("it’s «fine»") == normalize('it\'s "fine"')


def test_whitespace_runs_and_non_breaking_spaces_collapse():
    assert normalize("80%\u00a0de  mano\n de obra\t") == "80% de mano de obra"


def test_invisible_characters_and_soft_hyphens_are_removed():
    assert normalize("traba\u00adjadores\u200b") == "trabajadores"


def test_digits_and_separators_are_never_merged():
    assert normalize("1.500") != normalize("1,500")
    assert normalize("80%") != normalize("8%")


def test_case_and_accents_only_ignored_on_request():
    assert normalize("Río Negro") != normalize("rio negro")
    assert normalize("Río Negro", ignore_case=True, ignore_accents=True) == "rio negro"


def test_elisions_split_the_quote_into_fragments():
    for elision in ("…", "...", "[...]", "[…]", "(...)"):
        fragments = split_elisions(normalize(f"más de 600 {elision} ya están"))
        assert fragments == ["más de 600", "ya están"]


def test_trailing_elision_leaves_one_fragment():
    assert split_elisions(normalize("ya están trabajando [...]")) == ["ya están trabajando"]
