"""NEXUS. Сборка контекста по справочникам из NEXUS-02.xlsx."""
import argparse
from pathlib import Path

from openpyxl import load_workbook


def rows(sheet, start, columns, end=None):
    for row in sheet.iter_rows(min_row=start, max_row=end, min_col=columns[0],
                               max_col=columns[1], values_only=True):
        if any(x is not None for x in row):
            yield tuple("" if x is None else str(x).strip() for x in row)


def index(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Неоднозначная запись справочника {key}")
        result[key] = value
    return result


class ContextBuilder:
    def __init__(self, book):
        styles = book["Стили"]
        self.types = index(rows(styles, 6, (8, 9)))
        self.styles = index(
            ((name, state, prop), value if known == "Да" else "Нужен контекст")
            for name, state, prop, value, known in rows(styles, 6, (1, 5))
        )
        self.rules = index(
            ((version, kind, state, prop), (rule, norm))
            for version, kind, state, prop, rule, norm in rows(book["Правила"], 6, (1, 6))
        )
        self.versions = {key[0] for key in self.rules}
        self.exceptions = index(
            ((name, rule), (eid, allowed))
            for eid, name, rule, status, allowed in rows(book["Исключения"], 6, (1, 5))
            if status == "Согласовано"
        )

    def collect(self, name, version, state, prop, *, use_exceptions=True):
        """Возвращает строку контекста для одного свойства или причину отказа."""
        if not all((name, version, state, prop)):
            return "Уточнить запрос"
        if name not in self.types:
            return "Нет компонента"
        if version not in self.versions:
            return "Нет версии"
        key = version, self.types[name], state, prop
        if key not in self.rules:
            return "Нет правила"
        rule, norm = self.rules[key]
        actual = self.styles.get((name, state, prop), "Нет стиля")
        parts = [rule, norm, actual]
        if use_exceptions and (name, rule) in self.exceptions:
            eid, allowed = self.exceptions[name, rule]
            parts.append(f"{eid} допускает {allowed}")
        return " / ".join(parts)


def evaluate(builder, sheet):
    # Столбцы G–I с расчётами Excel не участвуют в сборке или оценке.
    cases = list(rows(sheet, 14, (1, 6), 43))
    if [row[0] for row in cases] != [f"T{i:02}" for i in range(1, 31)]:
        raise ValueError("Ожидаются тесты T01–T30 в строках 14–43")
    hits = control_hits = 0
    for case, *query, expected in cases:
        actual = builder.collect(*query)
        control = builder.collect(*query, use_exceptions=False)
        hits += actual == expected
        control_hits += control == expected
        print(case, "OK" if actual == expected else "FAIL", actual)
        if actual != expected:
            print("  Ожидалось:", expected)
        if control != expected:
            print("  Расхождение без исключений:", control)
    for label, count in [("Exact Match", hits), ("Без исключений", control_hits)]:
        print(f"{label}: {count}/{len(cases)} ({count / len(cases):.1%})")
    return int(hits != len(cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--book", type=Path, default=Path(__file__).with_name("NEXUS-02.xlsx"))
    parser.add_argument("--query", nargs=4, metavar=("КОМПОНЕНТ", "ВЕРСИЯ", "СОСТОЯНИЕ", "СВОЙСТВО"))
    args = parser.parse_args()
    book = load_workbook(args.book, read_only=True, data_only=True)
    try:
        builder = ContextBuilder(book)
        if args.query:
            print(builder.collect(*(x.strip() for x in args.query)))
            return 0
        return evaluate(builder, book["Проверка"])
    finally:
        book.close()


if __name__ == "__main__":
    raise SystemExit(main())
