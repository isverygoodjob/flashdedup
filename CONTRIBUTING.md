# Contributing

Thanks for your interest in flashdedup. This is a small, new project;
issues and pull requests are welcome.

## Ground rules

- **Standard library only.** The package must keep working with no
  third-party dependencies, on Python 3.10 or newer.
- **Tests for behaviour changes.** Add or update `unittest` cases in
  `tests/` for anything you change, especially normalisation and
  similarity edge cases (Chinese punctuation, full-width characters,
  mixed Chinese/English headlines).
- **Honest examples.** Sample data must be clearly invented sample
  headlines, not copied wire copy, and documentation must not claim
  users, downloads or benchmarks that do not exist.

## Development setup

```bash
git clone <repository-url>
cd flashdedup
python -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Running the tests

```bash
python -m unittest discover -s tests -v
```

The same command runs in CI on Python 3.10, 3.11 and 3.12.

## Reporting bugs

Please include the smallest JSONL input that reproduces the problem,
the command you ran (including `--threshold` and keyword flags), and
what you expected to be kept or dropped. For similarity surprises,
the output of `flashdedup.similarity(title_a, title_b)` is very
helpful.
