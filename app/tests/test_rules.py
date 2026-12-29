import pytest

from alfandega.rules import Item, assess

RATES = {"64": 1700, "49": 0, "85": 370}
RESTRICTED = {"93": "weapons and ammunition"}


def test_small_parcel_pays_vat_but_no_duty():
    result = assess([Item("640399", 1, 150_00)], RATES, RESTRICTED)
    assert (result.channel, result.duty_cents, result.vat_cents) == ("GREEN", 0, 34_50)


def test_duty_starts_one_cent_above_the_limit():
    result = assess([Item("640399", 1, 150_01)], RATES, RESTRICTED)
    assert result.duty_cents == 25_50
    assert result.vat_cents == 40_37  # 23% of 175.51


def test_each_item_uses_its_own_rate():
    result = assess([Item("640399", 2, 100_00), Item("490199", 1, 300_00)], RATES, RESTRICTED)
    assert result.duty_cents == 34_00


def test_restricted_goods_are_red_even_with_other_doubts():
    result = assess([Item("930200", 1, 20_000_00), Item("010121", 1, 1)], RATES, RESTRICTED)
    assert (result.channel, result.status) == ("RED", "HELD")
    assert result.reasons == (
        "restricted goods: weapons and ammunition",
        "no tariff for chapter 01",
        "value above the inspection threshold",
    )


@pytest.mark.parametrize(("value", "channel"), [(10_000_00, "GREEN"), (10_000_01, "YELLOW")])
def test_inspection_threshold(value, channel):
    assert assess([Item("490199", 1, value)], RATES, RESTRICTED).channel == channel


def test_a_chapter_without_a_tariff_is_never_released_automatically():
    result = assess([Item("010121", 1, 500)], RATES, RESTRICTED)
    assert (result.channel, result.status) == ("YELLOW", "HELD")
