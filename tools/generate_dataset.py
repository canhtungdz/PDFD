"""Khung sinh dataset có seed cố định và ground truth."""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Chưa triển khai; xem README.md và docs/README.md.",
    )
    parser.parse_args()
    # TODO: Implement reproducible D1-D8 datasets and write ground truth outside the input directory.
    parser.error("Chưa triển khai chức năng; đây chỉ là file khởi tạo.")


if __name__ == "__main__":
    main()

