from cmodel import cap, fs, store, sys


@cap(fs_write=["out"], store=True)
def main() -> None:
    report = f"cpu={sys.cpu_percent():.1f}% memory={sys.memory_percent():.1f}%\n"
    fs.write_text("out/report.txt", report)
    store.set("last_report", report)
    print(report, end="")


if __name__ == "__main__":
    main()
