"""Khung benchmark tuần tự, warm-cache và xuất CSV."""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Chưa triển khai; xem README.md và docs/README.md.",
    )
    parser.parse_args()
    # TODO: Check correctness, run one warm-up and at least five measured runs per configuration, then export CSV.
    parser.error("Chưa triển khai chức năng; đây chỉ là file khởi tạo.")


if __name__ == "__main__":
    main()

