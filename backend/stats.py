"""Расчёт статистики по цифрам в содержимом файлов."""

DIGITS = [str(d) for d in range(10)]


def count_digits(content: str) -> dict[str, int]:
    counts = {d: 0 for d in DIGITS}
    for ch in content:
        if ch in counts:
            counts[ch] += 1
    return counts


def compute(files: list[tuple[str, str]]) -> dict:
    """Считает общую статистику и статистику по каждому файлу.

    files: список кортежей (имя, содержимое).
    """
    overall = {d: 0 for d in DIGITS}
    per_file = []
    for name, content in files:
        counts = count_digits(content)
        for d in DIGITS:
            overall[d] += counts[d]
        per_file.append(
            {"name": name, "counts": counts, "total": sum(counts.values())}
        )
    return {
        "overall": overall,
        "overall_total": sum(overall.values()),
        "per_file": per_file,
        "file_count": len(files),
    }
