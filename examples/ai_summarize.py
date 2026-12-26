from cmodel import cap, llm


@cap(llm=True)
def main() -> None:
    print(llm.ask("Summarize why local AI is useful in one sentence."))


if __name__ == "__main__":
    main()
