"""Нагрузочная проверка: одновременные запросы к запущенному серверу.

Запуск: python tests/load_test.py http://127.0.0.1:5794 [потоков] [запросов на страницу]
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from urllib.request import urlopen

PAGES = ["/", "/programs", "/programs/1", "/faq", "/news"]


def load(url):
    start = time.perf_counter()
    with urlopen(url, timeout=30) as answer:
        answer.read()
        return (time.perf_counter() - start) * 1000, answer.status


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5794"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    print(f"Потоков: {workers}, запросов на страницу: {count}")
    for page in PAGES:
        start = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(load, [host + page] * count))
        spent = time.perf_counter() - start
        times = sorted(r[0] for r in results)
        errors = sum(r[1] != 200 for r in results)
        print(f"{page:<14} среднее {mean(times):6.1f} мс   95 % запросов до {times[int(count * .95) - 1]:6.1f} мс   "
              f"{count / spent:5.0f} запр./с   ошибок {errors}")


if __name__ == "__main__":
    main()
