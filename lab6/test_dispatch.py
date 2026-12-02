"""Тесты без pytest: только assert и счётчик пройденных.
Запуск: python test_dispatch.py
Отчёт: построчно "ок <имя>" / "FAIL <имя> <причина>", в конце счёт.
"""
import os
from models import make_shipment, add_reference, remove_reference, PRODUCTS, DICT_PATH
from storage import Registry
from search import multi, by_product, by_status, by_destination
from sorting import sort_ids, sort_by_keys
from report import summary, export_summary

TEST_JSON = "shipments_test.json"

# подготовка: чистый реестр, демо-набор из main.py
for p in (TEST_JSON, DICT_PATH, "summary.json"):
    if os.path.exists(p):
        os.remove(p)

reg = Registry(TEST_JSON)
demo = [
    ("2026-10-05", "АИ-92", 2400, "НПЗ Омск", "жд", "доставлено"),
    ("2026-11-02", "ДТ", 5100, "Станция Войновка", "жд", "в пути"),
    ("2026-11-18", "АИ-95", 1800, "НПЗ Омск", "авто", "погрузка"),
    ("2026-11-20", "мазут М-100", 7300, "Порт Приморск", "вода", "план"),
    ("2026-11-25", "СУГ", 900, "ГНС Челябинск", "авто", "план"),
]
for date, product, volume, dest, transport, status in demo:
    reg.add(make_shipment(reg.next_id(), date, product, volume, dest, transport, status))

results = []  # (имя, пройден, причина провала)


def raises(exc, fn):
    """Ожидалось, что fn() бросит exc. Если нет или не тот тип — AssertionError."""
    try:
        fn()
    except exc:
        return
    except Exception as other:
        raise AssertionError(f"ожидался {exc.__name__}, получен {other.__name__}: {other}") from other
    raise AssertionError(f"{exc.__name__} не поднят")


def check(name, fn):
    try:
        fn()
        results.append((name, True, ""))
    except AssertionError as exc:
        results.append((name, False, f"assert: {exc}"))
    except Exception as exc:
        results.append((name, False, f"{type(exc).__name__}: {exc}"))


# тесты
def t01_multi_empty():
    # ни одного критерия: список множеств пуст -> set(), а не None
    ids = multi(reg)
    assert ids == set()
    assert isinstance(ids, set)


def t02_multi_one_criterion():
    # пересечение начинается с None: один критерий возвращается сам, не обнуляется
    ids = multi(reg, status="в пути")
    assert ids == by_status(reg, "в пути") == {2}
    # пустой критерий не участвует: date_from/date_to None не сужают результат
    assert multi(reg, status="в пути", date_from=None, date_to=None) == ids


def t03_copy_not_link():
    # by_product возвращает копию: порча возвращённого множества не трогает индекс
    ids = by_product(reg, "АИ-92")
    ids.add(999)
    assert 999 not in reg.by_product["АИ-92"]
    assert reg.by_product["АИ-92"] == {1}


def t04_add_reference_twice():
    # первое пополнение True и значение в справочнике; повторное False
    assert add_reference("products", "Керосин ТС-1") is True
    assert "Керосин ТС-1" in PRODUCTS
    assert add_reference("products", "Керосин ТС-1") is False
    # неизвестный справочник — KeyError (не тихий False и не падение)
    raises(KeyError, lambda: add_reference("no_such", "x"))


def t05_shipment_after_refill():
    # пополнение работает без перезапуска: make_shipment читает ссылку PRODUCTS
    rec = make_shipment(reg.next_id(), "2026-11-30", "Керосин ТС-1", 1200, "НПЗ Омск", "жд", "план")
    assert rec["product"] == "Керосин ТС-1"
    # значение не из справочника — ValueError (проверка идёт по пополненному множеству)
    raises(ValueError, lambda: make_shipment(reg.next_id(), "2026-11-30", "бензин Б-70", 100, "Омск", "жд", "план"))


def t06_volume_bounds():
    # границы диапазона (0; 100000]: 0 и 100001 — ValueError, 100000 принимается
    raises(ValueError, lambda: make_shipment(reg.next_id(), "2026-11-30", "АИ-92", 0, "Омск", "жд", "план"))
    raises(ValueError, lambda: make_shipment(reg.next_id(), "2026-11-30", "АИ-92", 100_001, "Омск", "жд", "план"))
    rec = make_shipment(reg.next_id(), "2026-11-30", "АИ-92", 100_000, "Омск", "жд", "план")
    assert rec["volume"] == 100_000


def t07_delete_removes_index_key():
    # «Порт Приморск» несёт только id=4: после удаления ключа в индексе нет
    assert reg.by_destination["Порт Приморск"] == {4}
    assert reg.delete(4) is True
    assert "Порт Приморск" not in reg.by_destination
    assert 4 not in reg.by_status["план"]
    assert reg.get(4) is None
    # несуществующий id — False, без исключения
    assert reg.delete(999) is False


def t08_sort_two_keys_ties():
    # равные первые значения ("авто" у id 3 и 5) — порядок решает второй ключ (дата)
    assert sort_by_keys(reg, {3, 5}, "transport", "date") == [3, 5]
    # пустое множество: sorted не падает, возвращается список, не None
    assert sort_by_keys(reg, set(), "status", "date") == []
    assert sort_ids(reg, set()) == []


def t09_bad_key_before_sort():
    # неизвестный ключ (в т.ч. с пробелом) — ValueError ДО начала сортировки
    snapshot = dict(reg.records)
    raises(ValueError, lambda: sort_by_keys(reg, reg.all_ids(), "product "))
    raises(ValueError, lambda: sort_ids(reg, reg.all_ids(), " date"))
    assert reg.records == snapshot  # реестр не изменён, ошибка пришла раньше работы


def t10_summary_equal_groups():
    # одна группировка по одному множеству id: суммы тонн по продуктам и статусам равны
    ids = reg.all_ids()
    s = summary(reg, ids)
    assert s["shipments"] == len(ids) == 5
    assert abs(sum(s["volume_by_product"].values()) - sum(s["volume_by_status"].values())) < 1e-9
    # НПЗ Омск встречается дважды (id 1 и 3) -> уникальных пунктов 4, не 5
    assert s["unique_destinations"] == 4


def t11_save_load_roundtrip():
    # save -> новый Registry по тому же пути: записи и индексы совпадают
    reg.save()
    reg2 = Registry(TEST_JSON)
    assert reg2.records == reg.records
    assert reg2.by_product == reg.by_product
    assert reg2.by_status == reg.by_status


def t12_extensions_check():
    # Проверка заданий 5.2 (удаление из справочника, редактирование, поиск по подстроке, экспорт)
    # 1. Удаление используемого значения запрещено
    ok, _ = remove_reference("products", "АИ-92", reg)
    assert ok is False
    # Удаление неиспользуемого («Керосин ТС-1» добавлен в t04, но записей с ним нет) разрешено
    ok, _ = remove_reference("products", "Керосин ТС-1", reg)
    assert ok is True

    # 2. Поиск по подстроке
    assert by_destination(reg, "Омск", substring=True) == {1, 3}

    # 3. Редактирование записи и обновление индекса
    reg.edit(1, product="ДТ")
    assert 1 not in reg.by_product.get("АИ-92", set())
    assert 1 in reg.by_product["ДТ"]
    reg.edit(1, product="АИ-92")  # возвращаем как было

    # 4. Экспорт сводки
    out = export_summary(reg)
    assert os.path.exists(out)


# прогон: сводка и roundtrip идут ДО удаления
for fn in (t01_multi_empty, t02_multi_one_criterion, t03_copy_not_link,
           t04_add_reference_twice, t05_shipment_after_refill, t06_volume_bounds,
           t10_summary_equal_groups, t11_save_load_roundtrip,
           t07_delete_removes_index_key, t08_sort_two_keys_ties, t09_bad_key_before_sort,
           t12_extensions_check):
    check((fn.__doc__ or fn.__name__).strip().splitlines()[0], fn)

passed = sum(1 for _, ok, _ in results if ok)
for name, ok, detail in results:
    print(f"{'ок  ' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail else ""))
print(f"\n{passed} из {len(results)} пройдено")
if passed != len(results):
    raise SystemExit(1)
