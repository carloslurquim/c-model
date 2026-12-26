from cmodel import cap, fs, time


@cap(fs_read=["."], fs_write=["out"])
def main() -> None:
    fs.write_text("out/backup.txt", time.now_iso())


if __name__ == "__main__":
    main()
