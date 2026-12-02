"""Реестр отгрузок: словарь записей + словари-индексы."""
import json
import os
from models import make_shipment


class Registry:
    def __init__(self, path="shipments.json"):
        self.path = path
        self.records = {}  # id -> запись (dict)
        self.by_product = {}  # значение -> set[int]
        self.by_destination = {}
        self.by_status = {}
        self.load()

    # индексы
    def _index_add(self, rec):
        for index, field in ((self.by_product, "product"),
                             (self.by_destination, "destination"),
                             (self.by_status, "status")):
            index.setdefault(rec[field], set()).add(rec["id"])

    def _index_remove(self, rec):
        for index, field in ((self.by_product, "product"),
                             (self.by_destination, "destination"),
                             (self.by_status, "status")):
            ids = index.get(rec[field])
            if ids is not None:
                ids.discard(rec["id"])
                if not ids:
                    del index[rec[field]]

    def rebuild_indexes(self):
        self.by_product.clear()
        self.by_destination.clear()
        self.by_status.clear()
        for rec in self.records.values():
            self._index_add(rec)

    # персистентность
    def load(self):
        if not os.path.exists(self.path):
            return
        with open(self.path, encoding="utf-8") as fh:
            raw = json.load(fh)
        self.records = {int(k): v for k, v in raw.items()}
        self.rebuild_indexes()

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.records, fh, ensure_ascii=False, indent=2)

    # операции
    def next_id(self):
        return max(self.records, default=0) + 1

    def add(self, rec):
        self.records[rec["id"]] = rec
        self._index_add(rec)
        self.save()

    def edit(self, shipment_id, **fields):
        """Редактирование записи с обновлением индексов (Задание 5.2 № 2)."""
        old_rec = self.records.get(shipment_id)
        if old_rec is None:
            raise KeyError(f"запись id={shipment_id} не найдена")

        # Формируем обновлённые значения и валидируем через make_shipment
        merged = dict(old_rec)
        for k, v in fields.items():
            if v is not None and k in merged and k != "id":
                merged[k] = v

        new_rec = make_shipment(
            shipment_id=merged["id"],
            date=merged["date"],
            product=merged["product"],
            volume=merged["volume"],
            destination=merged["destination"],
            transport=merged["transport"],
            status=merged["status"],
        )

        # Сначала снимаем старые индексы, обновляем запись, добавляем новые индексы
        self._index_remove(old_rec)
        self.records[shipment_id] = new_rec
        self._index_add(new_rec)
        self.save()
        return new_rec

    def delete(self, shipment_id):
        rec = self.records.pop(shipment_id, None)
        if rec is not None:
            self._index_remove(rec)
            self.save()
        return rec is not None

    def get(self, shipment_id):
        return self.records.get(shipment_id)

    def all_ids(self):
        return set(self.records)
