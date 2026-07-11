# Мини-магазин. Где-то здесь спрятаны ТРИ бага.
# Проверка: python3 practice/proverka.py

TOVARY = {
    "хлеб": 40,
    "молоко": 95,
    "сыр": 350,
    "шоколад": 120,
}


def cena(tovar):
    """Цена одного товара."""
    if tovar not in TOVARY:
        raise ValueError(f"Нет такого товара: {tovar}")
    return TOVARY[tovar]


def summa_korziny(korzina):
    """Сумма всех товаров в корзине (список названий)."""
    total = 0
    for tovar in korzina:
        total = cena(tovar)
    return total


def so_skidkoy(summa):
    """Скидка 10% на заказы ОТ 500 рублей (включительно)."""
    if summa > 500:
        return summa * 0.9
    return summa


def srednyaya_cena(korzina):
    """Средняя цена товара в корзине."""
    return summa_korziny(korzina) // len(korzina)
