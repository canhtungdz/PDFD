"""Khung kiểm tra CLI/JSON Contract v1.0 và đối chiếu ground truth."""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Chưa triển khai; xem README.md và docs/README.md.",
    )
    parser.parse_args()
    # TODO: Validate the contract and compare duplicate groups against ground truth across thread counts.
    parser.error("Chưa triển khai chức năng; đây chỉ là file khởi tạo.")


if __name__ == "__main__":
    main()

