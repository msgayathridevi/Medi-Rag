"""Ask questions in the terminal (no Telegram token needed)."""
from medirag.graph import ask

if __name__ == "__main__":
    previous = ""
    while True:
        try:
            question = input("\nAsk (exit to quit): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() == "exit":
            break
        if question:
            result = ask(question, previous, records=True)
            previous = result.get("query", previous)
            print("\n" + result["answer"])
