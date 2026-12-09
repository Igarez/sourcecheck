from sourcecheck.document import Document
from sourcecheck.match import closest_passage, find_quote

SOURCE = """Título del artículo

La obra emplea actualmente a más de 1.500 trabajadores de manera simultánea
en sus distintos frentes, con un 80% de mano de obra rionegrina.
La terminal tendrá una capacidad de 180% respecto de la anterior, y los traba-
jadores vienen de toda la provincia.
"""


def doc(**opts):
    return Document.from_text(SOURCE, **opts)


def test_exact_quote_is_found_with_its_line():
    found = find_quote("La obra emplea actualmente a más de 1.500 trabajadores", doc())
    assert found is not None
    assert found.location == "line 3"


def test_quote_that_crosses_a_line_break_is_found():
    assert find_quote("de manera simultánea en sus distintos frentes", doc())


def test_typographic_differences_do_not_matter():
    assert find_quote("con un 80%\u00a0de mano de obra rionegrina", doc())


def test_a_changed_number_is_not_found():
    assert find_quote("emplea actualmente a más de 2.000 trabajadores", doc()) is None


def test_a_fragment_never_matches_inside_a_word_or_number():
    assert find_quote("80% respecto de la anterior", doc()) is None
    assert find_quote("180% respecto de la anterior", doc())


def test_layout_hyphenation_is_undone():
    found = find_quote("los trabajadores vienen de toda la provincia", doc())
    assert found is not None and found.location == "line 5"


def test_elided_fragments_must_appear_in_order():
    assert find_quote("La obra emplea [...] mano de obra rionegrina", doc())
    assert find_quote("mano de obra rionegrina [...] La obra emplea", doc()) is None


def test_case_is_ignored_only_on_request():
    assert find_quote("LA OBRA EMPLEA", doc()) is None
    assert find_quote("LA OBRA EMPLEA", doc(ignore_case=True), ignore_case=True)


def test_closest_passage_points_at_the_rounded_quote():
    quote = "La obra emplea a 2.000 trabajadores, con un 80% de mano de obra local."
    closest = closest_passage(quote, doc())
    assert closest is not None
    assert "1.500 trabajadores" in closest.text
    assert closest.location == "line 3"
    assert (closest.matched_words, closest.quote_words) == (12, 14)
    assert closest.similarity == 12 / 14


def test_closest_passage_on_empty_document_is_none():
    assert closest_passage("anything", Document.from_text("")) is None
