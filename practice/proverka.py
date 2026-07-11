"""Проверка магазина. Запуск: python3 practice/proverka.py"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))
from magazin import summa_korziny, so_skidkoy, srednyaya_cena

PROVERKI = [
    ("сумма корзины [хлеб, молоко]", summa_korziny, [["хлеб", "молоко"]], 135),
    ("сумма корзины [сыр, шоколад, хлеб]", summa_korziny, [["сыр", "шоколад", "хлеб"]], 510),
    ("скидка на 500 руб (ровно 500 — скидка есть)", so_skidkoy, [500], 450.0),
    ("скидка на 600 руб", so_skidkoy, [600], 540.0),
    ("без скидки на 499 руб", so_skidkoy, [499], 499),
    ("средняя цена [хлеб, молоко]", srednyaya_cena, [["хлеб", "молоко"]], 67.5),
    ("средняя цена [молоко, шоколад]", srednyaya_cena, [["молоко", "шоколад"]], 107.5),
]

oshibki = 0
for nazvanie, func, argumenty, ozhidanie in PROVERKI:
    try:
        rezultat = func(*argumenty)
    except Exception as e:  # noqa: BLE001
        print(f"❌ {nazvanie}: упало с ошибкой {e!r}")
        oshibki += 1
        continue
    if rezultat == ozhidanie:
        print(f"✅ {nazvanie}")
    else:
        print(f"❌ {nazvanie}: ожидалось {ozhidanie}, получилось {rezultat}")
        oshibki += 1

print()
if oshibki:
    print(f"Провалено проверок: {oshibki}. Ищи баги в magazin.py!")
    sys.exit(1)
print("ВСЕ ПРОВЕРКИ ПРОШЛИ 🎉")
