# Quran Search

Search the Holy Quran in Python for any Arabic word or sentence/phrase and list every matching location together with the ayah before and the ayah after (including surah number, ayah number, and ayah text).

## Usage

### Graphical User Interface (GUI)

Launch the desktop GUI directly or via the `--gui` flag:

```bash
python quran_gui.py
```

or:

```bash
python quran_search.py --gui
```

### Command Line

Search for a word or sentence directly:

```bash
python quran_search.py "إن الله مع الصابرين"
```

Interactive mode (prompts for queries repeatedly):

```bash
python quran_search.py
```

### Useful Options

- `--whole-word`: Match whole words/phrases rather than substrings.
- `--strict`: Ignore tashkeel/diacritics, but distinguish letter forms (`أ`/`إ`/`آ`/`ا`, `ة`/`ه`, `ى`/`ي`).
- `--exact`: Require exact character and diacritic matching.
- `--surah N`: Limit search to surah number `N` (1–114).
- `--within-surah`: Do not cross surah boundaries when showing the ayah before/after.
- `--no-tashkeel`: Print ayah text without diacritics/pause marks.
- `--json`: Output results as JSON.
- `--config PATH`: Path to a JSON configuration file (defaults to `config.json`).

### Configuration Files

- **IDE Run Configurations** (`.idea/runConfigurations/`):
  - **Quran Search GUI** — launches `quran_gui.py` in a standalone RTL-native desktop app window.
  - **Quran Search** — runs `quran_search.py` in interactive mode using the project `.venv` with UTF-8 terminal emulation.
  - **Run Tests** — runs the `unittest` suite in `tests/`.
- **App Settings** (`config.json`): Sets default options (`data_file`, `whole_word`, `strict`, `exact`, `within_surah`, `show_tashkeel`, `json`, `default_query`). Command-line flags override `config.json`.

### Python API

```python
from quran_search import load_quran, search_quran

ayahs = load_quran()
results = search_quran(ayahs, "إن الله مع الصابرين")

for item in results:
    print("Before:", item.before)
    print("Match :", item.match)
    print("After :", item.after)
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```
