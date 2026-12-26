from cmodel import cap, fs, store, sys


def _percent(value: float | None) -> str:
    return "unavailable" if value is None else f"{value:.1f}%"


@cap(fs_write=["out"], store=True)
def main() -> None:
    report = (
        f"cpu={_percent(sys.cpu_percent())} "
        f"memory={_percent(sys.memory_percent())}\n"
    )
    fs.write_text("out/report.txt", report)
    store.set("last_report", report)
    print(report, end="")


if __name__ == "__main__":
    main()
