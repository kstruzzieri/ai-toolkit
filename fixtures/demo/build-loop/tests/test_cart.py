from shop.cart import Cart


def test_an_empty_cart_totals_zero():
    assert Cart().total() == 0


def test_one_item_added_once():
    cart = Cart()
    cart.add("tea", 450)
    assert cart.total() == 450
