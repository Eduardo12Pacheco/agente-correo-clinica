"""Regenerate the committed deterministic corpus (thin wrapper, S63)."""

from pathlib import Path

from clinic_email_agent.corpus.builder import write_corpus

if __name__ == "__main__":
    count = write_corpus(Path("corpus"))
    print(f"Built {count} emails into corpus/")
