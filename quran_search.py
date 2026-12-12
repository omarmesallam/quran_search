from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import io
import re
import sys
import urllib.request

DEFAULT_DATA_PATH = Path(__file__).resolve().parent / "data" / "quran.json"
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.json"

QURAN_EDITION_URL = (
    "https://cdn.jsdelivr.net/gh/fawazahmed0/quran-api@1/editions/ara-quransimple.json"
)
QURAN_INFO_URL = "https://cdn.jsdelivr.net/gh/fawazahmed0/quran-api@1/info.json"
BISMILLAH_PREFIX = "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ "

# Arabic diacritics, superscript alef (dagger alef), and Quranic annotation/pause marks
_ARABIC_MARKS_RE = re.compile(
    r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640\ufeff]"
)
_WHITESPACE_RE = re.compile(r"\s+")
_LETTER_TRANSLATION = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
    }
)


@dataclass(frozen=True)
class Ayah:
    surah_number: int
    surah_name: str
    surah_english_name: str
    aya_number: int
    text: str
    global_index: int


@dataclass(frozen=True)
class SearchResult:
    match: Ayah
    before: Ayah | None
    after: Ayah | None


def strip_diacritics(text: str) -> str:
    """Remove Arabic tashkeel, Quranic pause marks, tatweel, and BOM, then normalize spaces."""
    cleaned = _ARABIC_MARKS_RE.sub("", text)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def normalize_arabic(
    text: str,
    *,
    remove_diacritics: bool = True,
    normalize_letters: bool = True,
) -> str:
    """Normalize Arabic text for flexible Quran word/sentence searching."""
    result = text.lstrip("\ufeff")
    if remove_diacritics:
        result = _ARABIC_MARKS_RE.sub("", result)
    if normalize_letters:
        result = result.translate(_LETTER_TRANSLATION)
    return _WHITESPACE_RE.sub(" ", result).strip()


def download_quran_data(data_path: Path = DEFAULT_DATA_PATH) -> Path:
    """Download clean Imlaei Quran text and surah metadata and cache it locally."""
    headers = {"User-Agent": "Mozilla/5.0"}

    quran_req = urllib.request.Request(QURAN_EDITION_URL, headers=headers)
    with urllib.request.urlopen(quran_req, timeout=30) as resp:
        quran_raw = json.loads(resp.read().decode("utf-8"))["quran"]

    info_req = urllib.request.Request(QURAN_INFO_URL, headers=headers)
    with urllib.request.urlopen(info_req, timeout=30) as resp:
        info_raw = json.loads(resp.read().decode("utf-8"))["chapters"]

    chapters = {c["chapter"]: c for c in info_raw}
    surahs_map: dict[int, dict] = {}

    for item in quran_raw:
        s_num = int(item["chapter"])
        a_num = int(item["verse"])
        text = item["text"].lstrip("\ufeff").strip()
        if s_num not in (1, 9) and a_num == 1 and text.startswith(BISMILLAH_PREFIX):
            text = text[len(BISMILLAH_PREFIX) :].strip()

        if s_num not in surahs_map:
            ch = chapters[s_num]
            surahs_map[s_num] = {
                "number": s_num,
                "name": ch["arabicname"],
                "englishName": ch["name"],
                "englishNameTranslation": ch["englishname"],
                "ayahs": [],
            }

        surahs_map[s_num]["ayahs"].append(
            {
                "numberInSurah": a_num,
                "text": text,
            }
        )

    ordered = [surahs_map[i] for i in sorted(surahs_map)]
    data_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
    return data_path


def load_quran(
    data_path: Path = DEFAULT_DATA_PATH,
    *,
    auto_download: bool = True,
) -> list[Ayah]:
    """Load all Quran ayahs as an ordered list of Ayah objects."""
    if not data_path.exists():
        if not auto_download:
            raise FileNotFoundError(f"Quran dataset not found at: {data_path}")
        download_quran_data(data_path)

    raw_surahs = json.loads(data_path.read_text(encoding="utf-8"))
    ayahs: list[Ayah] = []
    idx = 0
    for surah in raw_surahs:
        s_num = int(surah["number"])
        s_name = surah.get("name", f"Surah {s_num}")
        s_en = surah.get("englishName", "")
        for ayah in surah["ayahs"]:
            ayahs.append(
                Ayah(
                    surah_number=s_num,
                    surah_name=s_name,
                    surah_english_name=s_en,
                    aya_number=int(ayah["numberInSurah"]),
                    text=ayah["text"],
                    global_index=idx,
                )
            )
            idx += 1
    return ayahs


def search_quran(
    ayahs: list[Ayah],
    query: str,
    *,
    whole_word: bool = False,
    strict_letters: bool = False,
    exact: bool = False,
    surah: int | None = None,
    within_surah_bounds: bool = False,
) -> list[SearchResult]:
    """
    Search Quran ayahs for a word or sentence and return every match with
    its preceding and following ayah.
    """
    remove_diacritics = not exact
    normalize_letters = not (strict_letters or exact)

    norm_query = normalize_arabic(
        query,
        remove_diacritics=remove_diacritics,
        normalize_letters=normalize_letters,
    )
    if not norm_query:
        return []

    if whole_word:
        pattern = re.compile(rf"(?<!\w){re.escape(norm_query)}(?!\w)")
    else:
        pattern = None

    results: list[SearchResult] = []
    total = len(ayahs)

    for i, ayah in enumerate(ayahs):
        if surah is not None and ayah.surah_number != surah:
            continue

        norm_text = normalize_arabic(
            ayah.text,
            remove_diacritics=remove_diacritics,
            normalize_letters=normalize_letters,
        )

        matched = (
            bool(pattern.search(norm_text))
            if pattern is not None
            else (norm_query in norm_text)
        )
        if not matched:
            continue

        before = ayahs[i - 1] if i > 0 else None
        after = ayahs[i + 1] if i + 1 < total else None

        if within_surah_bounds:
            if before is not None and before.surah_number != ayah.surah_number:
                before = None
            if after is not None and after.surah_number != ayah.surah_number:
                after = None

        results.append(SearchResult(match=ayah, before=before, after=after))

    return results


def find_match_spans(
    text: str,
    query: str,
    *,
    whole_word: bool = False,
    strict_letters: bool = False,
    exact: bool = False,
) -> list[tuple[int, int]]:
    """
    Return (start, end) character index spans in `text` corresponding to matches of `query`.
    Indices include any trailing diacritics attached to the matched characters.
    """
    remove_diacritics = not exact
    normalize_letters = not (strict_letters or exact)

    norm_query = normalize_arabic(
        query,
        remove_diacritics=remove_diacritics,
        normalize_letters=normalize_letters,
    )
    if not norm_query:
        return []

    # Build normalized characters paired with original [start, end) spans
    norm_chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []

    for idx, raw_ch in enumerate(text):
        if idx == 0 and raw_ch == "\ufeff":
            continue
        if remove_diacritics and _ARABIC_MARKS_RE.match(raw_ch):
            if norm_chars and norm_chars[-1] != " ":
                ends[-1] = idx + 1
            continue

        if raw_ch.isspace():
            if norm_chars and norm_chars[-1] != " ":
                norm_chars.append(" ")
                starts.append(idx)
                ends.append(idx + 1)
            elif norm_chars and norm_chars[-1] == " ":
                ends[-1] = idx + 1
            continue

        mapped = raw_ch.translate(_LETTER_TRANSLATION) if normalize_letters else raw_ch
        norm_chars.append(mapped)
        starts.append(idx)
        ends.append(idx + 1)

    if norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        starts.pop()
        ends.pop()

    norm_text = "".join(norm_chars)
    if not norm_text:
        return []

    if whole_word:
        pattern = re.compile(rf"(?<!\w){re.escape(norm_query)}(?!\w)")
    else:
        pattern = re.compile(re.escape(norm_query))

    return [
        (starts[m.start()], ends[m.end() - 1])
        for m in pattern.finditer(norm_text)
        if m.end() > m.start()
    ]


def _display_text(ayah: Ayah, *, show_tashkeel: bool) -> str:
    return ayah.text if show_tashkeel else strip_diacritics(ayah.text)


def format_ayah_line(
    label: str,
    ayah: Ayah | None,
    *,
    empty_note: str,
    show_tashkeel: bool = True,
) -> str:
    if ayah is None:
        return f"  {label:<7}: {empty_note}"
    text = _display_text(ayah, show_tashkeel=show_tashkeel)
    return (
        f"  {label:<7}: Surah {ayah.surah_number} ({ayah.surah_english_name} / {ayah.surah_name}), "
        f"Aya {ayah.aya_number} | {text}"
    )


def format_result(
    result: SearchResult,
    index: int,
    *,
    show_tashkeel: bool = True,
) -> str:
    lines = [
        f"[{index}] Surah {result.match.surah_number}, Aya {result.match.aya_number}",
        format_ayah_line(
            "Before",
            result.before,
            empty_note="(No previous aya)",
            show_tashkeel=show_tashkeel,
        ),
        format_ayah_line(
            "Match",
            result.match,
            empty_note="",
            show_tashkeel=show_tashkeel,
        ),
        format_ayah_line(
            "After",
            result.after,
            empty_note="(No next aya)",
            show_tashkeel=show_tashkeel,
        ),
    ]
    return "\n".join(lines)


def results_to_dict(
    query: str,
    results: list[SearchResult],
    *,
    show_tashkeel: bool = True,
) -> dict:
    def serialize(ayah: Ayah | None) -> dict | None:
        if ayah is None:
            return None
        data = asdict(ayah)
        if not show_tashkeel:
            data["text"] = strip_diacritics(ayah.text)
        return data

    return {
        "query": query,
        "total_matches": len(results),
        "results": [
            {
                "before": serialize(r.before),
                "match": serialize(r.match),
                "after": serialize(r.after),
            }
            for r in results
        ],
    }


def configure_utf8_console() -> None:
    """Ensure UTF-8 I/O on Windows consoles so Arabic text prints cleanly."""
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        if isinstance(stream, io.TextIOWrapper):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Search the Holy Quran for a word or sentence and display every matching "
            "location along with the aya before and the aya after."
        )
    )
    parser.add_argument(
        "query",
        nargs="?",
        help="Arabic word or sentence to search for. Omit to enter interactive mode.",
    )
    parser.add_argument(
        "--whole-word",
        action="store_true",
        help="Match only whole word/phrase boundaries rather than substrings.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Strip tashkeel, but distinguish letter variants (أ/إ/آ/ا, ة/ه, ى/ي).",
    )
    parser.add_argument(
        "--exact",
        action="store_true",
        help="Match exact text including tashkeel and letter forms.",
    )
    parser.add_argument(
        "--surah",
        type=int,
        default=None,
        help="Limit search to a specific surah number (1-114).",
    )
    parser.add_argument(
        "--within-surah",
        action="store_true",
        help="Do not cross surah boundaries when showing the aya before/after.",
    )
    parser.add_argument(
        "--no-tashkeel",
        action="store_true",
        help="Display aya text without diacritics/pause marks.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON.",
    )
    parser.add_argument(
        "--data-file",
        type=Path,
        default=None,
        help="Path to the Quran JSON file (defaults to config.json or data/quran.json).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to JSON configuration file (defaults to config.json).",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the desktop GUI.",
    )
    return parser


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict:
    """Load optional JSON configuration settings if the file exists."""
    if not config_path.exists():
        return {}
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Configuration file must contain a JSON object: {config_path}")
    return raw


def apply_config_to_args(args: argparse.Namespace, config: dict) -> argparse.Namespace:
    """Merge config.json defaults into parsed CLI args (CLI flags take precedence)."""
    if not args.whole_word and config.get("whole_word"):
        args.whole_word = True
    if not args.strict and config.get("strict"):
        args.strict = True
    if not args.exact and config.get("exact"):
        args.exact = True
    if not args.within_surah and config.get("within_surah"):
        args.within_surah = True
    if not args.no_tashkeel and config.get("show_tashkeel") is False:
        args.no_tashkeel = True
    if not args.json and config.get("json"):
        args.json = True
    if getattr(args, "data_file", None) is None:
        cfg_data_file = config.get("data_file")
        if isinstance(cfg_data_file, str) and cfg_data_file:
            p = Path(cfg_data_file)
            args.data_file = p if p.is_absolute() else Path(__file__).resolve().parent / p
        else:
            args.data_file = DEFAULT_DATA_PATH
    if getattr(args, "query", None) is None and config.get("default_query"):
        args.query = str(config["default_query"])
    return args


def run_search_and_print(
    ayahs: list[Ayah],
    query: str,
    args: argparse.Namespace,
) -> int:
    results = search_quran(
        ayahs,
        query,
        whole_word=args.whole_word,
        strict_letters=args.strict,
        exact=args.exact,
        surah=args.surah,
        within_surah_bounds=args.within_surah,
    )

    show_tashkeel = not args.no_tashkeel

    if args.json:
        payload = results_to_dict(query, results, show_tashkeel=show_tashkeel)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f'Query: "{query}" -> Found {len(results)} matching aya(s)\n')
    for idx, res in enumerate(results, start=1):
        print(format_result(res, idx, show_tashkeel=show_tashkeel))
        print("-" * 72)

    return 0


def main(argv: list[str] | None = None) -> int:
    configure_utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config(args.config)
    args = apply_config_to_args(args, config)

    if args.surah is not None and not (1 <= args.surah <= 114):
        parser.error("--surah must be between 1 and 114.")

    if args.gui:
        from quran_gui import launch_gui

        return launch_gui(config_path=args.config, initial_query=args.query)

    ayahs = load_quran(args.data_file)

    if args.query is not None:
        return run_search_and_print(ayahs, args.query, args)

    print("Quran Search (press Enter on empty line or type 'q' to quit)")
    while True:
        try:
            query = input("\nEnter word or sentence to search: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not query or query.lower() in {"q", "quit", "exit"}:
            break

        run_search_and_print(ayahs, query, args)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
