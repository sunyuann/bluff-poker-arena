import pytest

from backend.engine.cards import FULL_DECK, Card, Deck, Rank, Suit, format_cards, parse_cards


def test_card_round_trips_through_string() -> None:
    for card in FULL_DECK:
        assert Card.from_str(str(card)) is card


def test_card_encoding() -> None:
    assert Card(0) == Card.from_str("2c")
    assert Card(51) == Card.from_str("As")
    ace_spades = Card.of(Rank.ACE, Suit.SPADES)
    assert ace_spades.rank is Rank.ACE
    assert ace_spades.suit is Suit.SPADES
    assert ace_spades.pretty == "A♠"
    assert repr(ace_spades) == "Card('As')"


def test_card_parsing_is_case_insensitive() -> None:
    assert Card.from_str("tD") == Card.from_str("Td")


@pytest.mark.parametrize("bad", ["", "A", "1s", "Ax", "Asd"])
def test_invalid_card_strings_are_rejected(bad: str) -> None:
    with pytest.raises(ValueError, match="invalid card"):
        Card.from_str(bad)


@pytest.mark.parametrize("index", [-1, 52])
def test_card_index_out_of_range(index: int) -> None:
    with pytest.raises(ValueError, match=r"0\.\.51"):
        Card(index)


def test_parse_and_format_cards() -> None:
    cards = parse_cards("As Kd  qh")
    assert format_cards(cards) == "As Kd Qh"
    assert parse_cards("AsKd") == parse_cards("As Kd")
    with pytest.raises(ValueError, match="cannot parse"):
        parse_cards("AsK")


def test_full_deck_is_52_unique_cards() -> None:
    assert len(set(FULL_DECK)) == 52


def test_shuffle_is_deterministic_per_seed() -> None:
    a = Deck.shuffled(123).deal(52)
    b = Deck.shuffled(123).deal(52)
    c = Deck.shuffled(124).deal(52)
    assert a == b
    assert a != c
    assert sorted(a) == list(FULL_DECK)


def test_stacked_deck_deals_given_cards_first() -> None:
    top = parse_cards("As Ks Qs")
    deck = Deck.stacked(top)
    assert deck.deal(3) == top
    assert deck.remaining == 49
    assert set(deck.deal(49)).isdisjoint(top)


def test_cannot_overdeal_or_duplicate() -> None:
    deck = Deck.shuffled(1)
    deck.deal(50)
    with pytest.raises(ValueError, match="only 2 left"):
        deck.deal(3)
    with pytest.raises(ValueError, match="duplicate"):
        Deck(parse_cards("As As"))
