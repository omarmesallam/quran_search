from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import webbrowser

from quran_search import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_DATA_PATH,
    Ayah,
    find_match_spans,
    load_config,
    load_quran,
    search_quran,
    strip_diacritics,
)

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Quran Search — البحث في القرآن الكريم</title>
  <style>
    :root {
      --bg-page: #f5f2eb;
      --bg-card: #ffffff;
      --bg-header: #1b4332;
      --bg-badge: #e6f2ea;
      --bg-context: #f8fafc;
      --bg-match: #ebf7ef;
      --accent: #2d6a4f;
      --accent-dark: #1b4332;
      --border: #ddd6c8;
      --text-main: #102a43;
      --text-muted: #52606d;
      --highlight: #ffe082;
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      font-family: "Segoe UI", Tahoma, Arial, sans-serif;
      background: var(--bg-page);
      color: var(--text-main);
      height: 100vh;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }

    header {
      background: var(--bg-header);
      color: #ffffff;
      padding: 12px 22px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      flex-shrink: 0;
    }

    .header-left h1 {
      margin: 0;
      font-size: 1.25rem;
      font-weight: 700;
    }

    .header-left p {
      margin: 2px 0 0;
      font-size: 0.85rem;
      color: #d8f3dc;
    }

    .header-ar {
      font-size: 1.35rem;
      font-weight: 700;
      direction: rtl;
    }

    .controls-wrap {
      padding: 12px 18px 8px;
      flex-shrink: 0;
    }

    .controls-card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      box-shadow: 0 1px 3px rgba(16, 42, 67, 0.06);
    }

    .search-row {
      display: flex;
      gap: 8px;
      align-items: center;
    }

    .search-input {
      flex: 1;
      font-family: "Segoe UI", Tahoma, Arial, sans-serif;
      font-size: 1.25rem;
      padding: 8px 12px;
      border: 1px solid #cbd2d9;
      border-radius: 8px;
      background: #faf9f5;
      color: var(--text-main);
      direction: rtl;
      text-align: right;
      outline: none;
    }

    .search-input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 2px rgba(45, 106, 79, 0.15);
      background: #ffffff;
    }

    .btn {
      border: 1px solid #cbd2d9;
      background: #ffffff;
      color: var(--text-main);
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 0.92rem;
      cursor: pointer;
      font-weight: 600;
      transition: background 0.15s ease;
    }

    .btn:hover {
      background: #f0f4f8;
    }

    .btn-primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
      padding: 9px 18px;
      font-size: 1rem;
    }

    .btn-primary:hover {
      background: var(--accent-dark);
    }

    .options-row {
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      align-items: center;
      font-size: 0.92rem;
    }

    .options-row select {
      padding: 5px 8px;
      border: 1px solid #cbd2d9;
      border-radius: 6px;
      font-size: 0.92rem;
      background: #ffffff;
      max-width: 280px;
    }

    .options-row label {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      cursor: pointer;
      user-select: none;
    }

    .actions-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      justify-content: space-between;
    }

    .examples {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }

    .examples span {
      font-size: 0.85rem;
      color: var(--text-muted);
    }

    .chip {
      border: 1px solid #d5e5da;
      background: #f3faf5;
      color: var(--accent-dark);
      border-radius: 16px;
      padding: 4px 12px;
      font-size: 0.92rem;
      cursor: pointer;
      direction: rtl;
    }

    .chip:hover {
      background: #e1f2e6;
    }

    .toolbar-actions {
      display: flex;
      gap: 8px;
    }

    .workspace {
      flex: 1;
      min-height: 0;
      display: grid;
      grid-template-columns: 280px 1fr;
      gap: 12px;
      padding: 4px 18px 10px;
    }

    .pane {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 10px;
      display: flex;
      flex-direction: column;
      min-height: 0;
      overflow: hidden;
    }

    .pane-header {
      background: var(--bg-badge);
      color: var(--accent-dark);
      font-weight: 700;
      font-size: 0.92rem;
      padding: 9px 14px;
      border-bottom: 1px solid var(--border);
      flex-shrink: 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .locations-list {
      flex: 1;
      overflow-y: auto;
      padding: 6px;
    }

    .loc-item {
      width: 100%;
      text-align: left;
      background: transparent;
      border: none;
      border-radius: 6px;
      padding: 8px 10px;
      cursor: pointer;
      font-size: 0.9rem;
      color: var(--text-main);
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }

    .loc-item:hover {
      background: #eef6f0;
    }

    .loc-item.active {
      background: #d8f3dc;
      color: var(--accent-dark);
      font-weight: 700;
    }

    .loc-ar {
      direction: rtl;
      font-size: 0.95rem;
    }

    .results-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .result-card {
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: #ffffff;
      flex-shrink: 0;
    }

    .result-card-header {
      background: var(--bg-badge);
      color: var(--accent-dark);
      padding: 8px 14px;
      font-weight: 700;
      font-size: 0.95rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      border-bottom: 1px solid #d5e5da;
    }

    .aya-block {
      padding: 10px 16px;
      border-bottom: 1px solid #edf2f7;
      background: var(--bg-context);
    }

    .aya-block:last-child {
      border-bottom: none;
    }

    .aya-block.is-match {
      background: var(--bg-match);
    }

    .aya-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.85rem;
      font-weight: 700;
      color: var(--text-muted);
      margin-bottom: 6px;
    }

    .aya-block.is-match .aya-meta {
      color: var(--accent-dark);
    }

    .aya-text {
      direction: rtl;
      text-align: right;
      font-family: "Segoe UI", "Tahoma", "Arial", sans-serif;
      font-size: 1.32rem;
      line-height: 2.1;
      color: #102a43;
      unicode-bidi: isolate;
    }

    .aya-block.is-match .aya-text {
      font-size: 1.52rem;
      line-height: 2.25;
      color: #0b253a;
    }

    .aya-empty {
      font-size: 0.9rem;
      font-style: italic;
      color: #7b8794;
    }

    mark {
      background: var(--highlight);
      color: #000000;
      border-radius: 3px;
      font-weight: inherit;
    }

    .welcome-box {
      padding: 24px;
      color: var(--text-muted);
      line-height: 1.7;
    }

    .welcome-box h2 {
      margin-top: 0;
      color: var(--accent-dark);
    }

    footer {
      background: #eae6dc;
      color: #334e68;
      font-size: 0.85rem;
      padding: 6px 18px;
      flex-shrink: 0;
    }

    @media (max-width: 820px) {
      .workspace {
        grid-template-columns: 1fr;
      }
      .pane-locations {
        max-height: 180px;
      }
    }
  </style>
</head>
<body>
  <header>
    <div class="header-left">
      <h1>Quran Search</h1>
      <p id="dataset-meta">114 Surahs • 6,236 Ayahs • Shows matching aya with aya before &amp; aya after</p>
    </div>
    <div class="header-ar" dir="rtl" lang="ar">البحث في القرآن الكريم</div>
  </header>

  <section class="controls-wrap">
    <div class="controls-card">
      <div class="search-row">
        <button class="btn btn-primary" id="search-btn" type="button">Search بحث</button>
        <button class="btn" id="clear-btn" type="button">Clear</button>
        <input
          id="query-input"
          class="search-input"
          type="search"
          dir="rtl"
          lang="ar"
          placeholder="اكتب كلمة أو جملة للبحث في القرآن الكريم..."
          autocomplete="off"
        />
      </div>

      <div class="options-row">
        <div>
          <strong>Surah:</strong>
          <select id="surah-select">
            <option value="">All Surahs (1–114)</option>
          </select>
        </div>
        <label><input type="checkbox" id="opt-whole-word" /> Whole word</label>
        <label><input type="checkbox" id="opt-tashkeel" checked /> Show tashkeel</label>
        <label><input type="checkbox" id="opt-strict" /> Strict letters</label>
        <label><input type="checkbox" id="opt-exact" /> Exact match</label>
        <label><input type="checkbox" id="opt-within-surah" /> Within surah only</label>
      </div>

      <div class="actions-row">
        <div class="examples">
          <span>Examples:</span>
          <button class="chip" type="button" data-q="إن الله مع الصابرين">إن الله مع الصابرين</button>
          <button class="chip" type="button" data-q="لا إله إلا الله">لا إله إلا الله</button>
          <button class="chip" type="button" data-q="الحمد لله رب العالمين">الحمد لله رب العالمين</button>
          <button class="chip" type="button" data-q="الرحمن">الرحمن</button>
        </div>
        <div class="toolbar-actions">
          <button class="btn" id="copy-btn" type="button">Copy Results</button>
          <button class="btn" id="export-btn" type="button">Export JSON</button>
        </div>
      </div>
    </div>
  </section>

  <main class="workspace">
    <aside class="pane pane-locations">
      <div class="pane-header">
        <span>Matching Locations</span>
        <span id="count-badge">0</span>
      </div>
      <div class="locations-list" id="locations-list"></div>
    </aside>

    <section class="pane">
      <div class="pane-header">
        <span>Aya Before • Matched Aya • Aya After</span>
        <span id="query-badge"></span>
      </div>
      <div class="results-scroll" id="results-scroll"></div>
    </section>
  </main>

  <footer id="status-bar">Ready — Enter an Arabic word or sentence to search.</footer>

  <script>
    const queryInput = document.getElementById("query-input");
    const surahSelect = document.getElementById("surah-select");
    const optWholeWord = document.getElementById("opt-whole-word");
    const optTashkeel = document.getElementById("opt-tashkeel");
    const optStrict = document.getElementById("opt-strict");
    const optExact = document.getElementById("opt-exact");
    const optWithinSurah = document.getElementById("opt-within-surah");
    const locationsList = document.getElementById("locations-list");
    const resultsScroll = document.getElementById("results-scroll");
    const statusBar = document.getElementById("status-bar");
    const countBadge = document.getElementById("count-badge");
    const queryBadge = document.getElementById("query-badge");

    let lastPayload = null;

    function escapeHtml(str) {
      return str
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    function renderHighlightedArabic(text, spans) {
      if (!spans || spans.length === 0) {
        return escapeHtml(text);
      }
      let out = "";
      let cursor = 0;
      for (const [start, end] of spans) {
        if (start > cursor) {
          out += escapeHtml(text.slice(cursor, start));
        }
        out += "<mark>" + escapeHtml(text.slice(start, end)) + "</mark>";
        cursor = end;
      }
      if (cursor < text.length) {
        out += escapeHtml(text.slice(cursor));
      }
      return out;
    }

    function showWelcome() {
      locationsList.innerHTML = "";
      countBadge.textContent = "0";
      queryBadge.textContent = "";
      resultsScroll.innerHTML = `
        <div class="welcome-box">
          <h2>Search the Holy Quran</h2>
          <p>Type any Arabic word or sentence in the search box above and press <strong>Enter</strong>.</p>
          <p>Every matching aya will appear with the <strong>aya before</strong> and the <strong>aya after</strong> (including surah number, aya number, and full Arabic text).</p>
          <ul>
            <li>You can search with or without tashkeel (e.g. <span dir="rtl" lang="ar">الرحمن</span> or <span dir="rtl" lang="ar">إن الله مع الصابرين</span>).</li>
            <li>Click any example chip above to try a search immediately.</li>
          </ul>
        </div>
      `;
    }

    function buildAyaBlock(roleLabel, ayah, isMatch, emptyMsg) {
      if (!ayah) {
        return `
          <div class="aya-block">
            <div class="aya-meta"><span>${roleLabel}</span></div>
            <div class="aya-empty">${emptyMsg}</div>
          </div>
        `;
      }
      const textHtml = isMatch
        ? renderHighlightedArabic(ayah.text, ayah.spans)
        : escapeHtml(ayah.text);

      return `
        <div class="aya-block ${isMatch ? "is-match" : ""}">
          <div class="aya-meta">
            <span>${roleLabel} • Surah ${ayah.surah_number} (${escapeHtml(ayah.surah_english_name)}), Aya ${ayah.aya_number}</span>
            <span dir="rtl" lang="ar">${escapeHtml(ayah.surah_name)} • آية ${ayah.aya_number}</span>
          </div>
          <div class="aya-text" dir="rtl" lang="ar">${textHtml}</div>
        </div>
      `;
    }

    function renderResults(payload) {
      lastPayload = payload;
      locationsList.innerHTML = "";
      resultsScroll.innerHTML = "";
      countBadge.textContent = String(payload.total_matches);
      queryBadge.textContent = payload.query ? `"${payload.query}"` : "";

      if (payload.total_matches === 0) {
        statusBar.textContent = `No matches found for "${payload.query}".`;
        resultsScroll.innerHTML = `
          <div class="welcome-box">
            <h2>No matches found</h2>
            <p>No ayahs matched <strong>${escapeHtml(payload.query)}</strong>. Try relaxing Whole word, Strict letters, or Exact match options.</p>
          </div>
        `;
        return;
      }

      statusBar.textContent = `Found ${payload.total_matches} matching aya(s) for "${payload.query}".`;

      const locFrag = document.createDocumentFragment();
      const cardsFrag = document.createDocumentFragment();

      payload.results.forEach((item, idx) => {
        const num = idx + 1;
        const m = item.match;

        const locBtn = document.createElement("button");
        locBtn.type = "button";
        locBtn.className = "loc-item";
        locBtn.innerHTML = `
          <span>${num}. Surah ${m.surah_number}:${m.aya_number}</span>
          <span class="loc-ar" dir="rtl" lang="ar">${escapeHtml(m.surah_name)}</span>
        `;
        locBtn.addEventListener("click", () => {
          document.querySelectorAll(".loc-item.active").forEach((el) => el.classList.remove("active"));
          locBtn.classList.add("active");
          const card = document.getElementById(`match-card-${num}`);
          if (card) {
            card.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        });
        locFrag.appendChild(locBtn);

        const card = document.createElement("article");
        card.className = "result-card";
        card.id = `match-card-${num}`;
        card.innerHTML = `
          <div class="result-card-header">
            <span>#${num} — Surah ${m.surah_number} (${escapeHtml(m.surah_english_name)}) • Aya ${m.aya_number}</span>
            <span dir="rtl" lang="ar">${escapeHtml(m.surah_name)} • آية ${m.aya_number}</span>
          </div>
          ${buildAyaBlock("Before", item.before, false, "No previous aya (start of range)")}
          ${buildAyaBlock("Match", item.match, true, "")}
          ${buildAyaBlock("After", item.after, false, "No next aya (end of range)")}
        `;
        cardsFrag.appendChild(card);
      });

      locationsList.appendChild(locFrag);
      resultsScroll.appendChild(cardsFrag);
      resultsScroll.scrollTop = 0;
    }

    async function runSearch() {
      const q = queryInput.value.trim();
      if (!q) {
        lastPayload = null;
        showWelcome();
        statusBar.textContent = "Ready — Enter an Arabic word or sentence to search.";
        return;
      }

      statusBar.textContent = "Searching...";
      const params = new URLSearchParams({
        q,
        whole_word: String(optWholeWord.checked),
        show_tashkeel: String(optTashkeel.checked),
        strict: String(optStrict.checked),
        exact: String(optExact.checked),
        within_surah: String(optWithinSurah.checked),
      });
      if (surahSelect.value) {
        params.set("surah", surahSelect.value);
      }

      const resp = await fetch("/api/search?" + params.toString());
      const data = await resp.json();
      renderResults(data);
    }

    function clearSearch() {
      queryInput.value = "";
      lastPayload = null;
      showWelcome();
      statusBar.textContent = "Cleared. Enter a word or sentence to search.";
      queryInput.focus();
    }

    async function copyResults() {
      if (!lastPayload || lastPayload.total_matches === 0) {
        statusBar.textContent = "No search results to copy.";
        return;
      }
      const lines = [`Query: "${lastPayload.query}" -> Found ${lastPayload.total_matches} matching aya(s)\n`];
      lastPayload.results.forEach((item, idx) => {
        const m = item.match;
        lines.push(`[${idx + 1}] Surah ${m.surah_number}, Aya ${m.aya_number}`);
        lines.push(item.before ? `  Before : Surah ${item.before.surah_number}, Aya ${item.before.aya_number} | ${item.before.text}` : "  Before : (No previous aya)");
        lines.push(`  Match  : Surah ${m.surah_number}, Aya ${m.aya_number} | ${m.text}`);
        lines.push(item.after ? `  After  : Surah ${item.after.surah_number}, Aya ${item.after.aya_number} | ${item.after.text}` : "  After  : (No next aya)");
        lines.push("-".repeat(72));
      });
      await navigator.clipboard.writeText(lines.join("\n"));
      statusBar.textContent = `Copied ${lastPayload.total_matches} result(s) to clipboard.`;
    }

    function exportJson() {
      if (!lastPayload || lastPayload.total_matches === 0) {
        statusBar.textContent = "No search results to export.";
        return;
      }
      const cleanPayload = {
        query: lastPayload.query,
        total_matches: lastPayload.total_matches,
        results: lastPayload.results.map((r) => ({
          before: r.before,
          match: {
            surah_number: r.match.surah_number,
            surah_name: r.match.surah_name,
            surah_english_name: r.match.surah_english_name,
            aya_number: r.match.aya_number,
            text: r.match.text,
            global_index: r.match.global_index,
          },
          after: r.after,
        })),
      };
      const blob = new Blob([JSON.stringify(cleanPayload, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "quran_search_results.json";
      a.click();
      URL.revokeObjectURL(url);
      statusBar.textContent = `Exported ${lastPayload.total_matches} result(s) as JSON.`;
    }

    async function init() {
      const resp = await fetch("/api/meta");
      const meta = await resp.json();
      document.getElementById("dataset-meta").textContent =
        `${meta.surahs.length} Surahs • ${meta.total_ayahs.toLocaleString()} Ayahs • Shows matching aya with aya before & aya after`;

      for (const s of meta.surahs) {
        const opt = document.createElement("option");
        opt.value = String(s.number);
        opt.textContent = `${s.number}. ${s.english_name} — ${s.name}`;
        surahSelect.appendChild(opt);
      }

      optWholeWord.checked = Boolean(meta.config.whole_word);
      optTashkeel.checked = meta.config.show_tashkeel !== false;
      optStrict.checked = Boolean(meta.config.strict);
      optExact.checked = Boolean(meta.config.exact);
      optWithinSurah.checked = Boolean(meta.config.within_surah);

      if (meta.initial_query) {
        queryInput.value = meta.initial_query;
        await runSearch();
      } else {
        showWelcome();
      }
      queryInput.focus();
    }

    document.getElementById("search-btn").addEventListener("click", runSearch);
    document.getElementById("clear-btn").addEventListener("click", clearSearch);
    document.getElementById("copy-btn").addEventListener("click", copyResults);
    document.getElementById("export-btn").addEventListener("click", exportJson);

    queryInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runSearch();
      }
    });

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault();
        queryInput.focus();
        queryInput.select();
      } else if (e.key === "Escape") {
        clearSearch();
      }
    });

    [surahSelect, optWholeWord, optTashkeel, optStrict, optExact, optWithinSurah].forEach((el) => {
      el.addEventListener("change", () => {
        if (queryInput.value.trim()) {
          runSearch();
        }
      });
    });

    document.querySelectorAll(".chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        queryInput.value = btn.dataset.q || "";
        runSearch();
      });
    });

    window.addEventListener("pagehide", () => {
      if (navigator.sendBeacon) {
        navigator.sendBeacon("/api/shutdown", "");
      }
    });

    init();
  </script>
</body>
</html>
"""


class QuranAppState:
    def __init__(
        self,
        *,
        config_path: Path = DEFAULT_CONFIG_PATH,
        initial_query: str | None = None,
    ) -> None:
        self.config = load_config(config_path)
        cfg_data = self.config.get("data_file")
        if isinstance(cfg_data, str) and cfg_data:
            p = Path(cfg_data)
            self.data_path = p if p.is_absolute() else Path(__file__).resolve().parent / p
        else:
            self.data_path = DEFAULT_DATA_PATH

        self.ayahs: list[Ayah] = load_quran(self.data_path)
        self.initial_query = (
            initial_query
            if initial_query is not None
            else (self.config.get("default_query") or "")
        )

        seen: dict[int, tuple[str, str]] = {}
        for a in self.ayahs:
            if a.surah_number not in seen:
                seen[a.surah_number] = (a.surah_english_name, a.surah_name)

        self.surahs = [
            {"number": num, "english_name": en, "name": ar}
            for num, (en, ar) in sorted(seen.items())
        ]

    def build_meta_payload(self) -> dict:
        return {
            "total_ayahs": len(self.ayahs),
            "surahs": self.surahs,
            "config": self.config,
            "initial_query": self.initial_query,
        }

    def build_search_payload(
        self,
        query: str,
        *,
        whole_word: bool = False,
        strict: bool = False,
        exact: bool = False,
        within_surah: bool = False,
        show_tashkeel: bool = True,
        surah: int | None = None,
    ) -> dict:
        results = search_quran(
            self.ayahs,
            query,
            whole_word=whole_word,
            strict_letters=strict,
            exact=exact,
            surah=surah,
            within_surah_bounds=within_surah,
        )

        def serialize_ayah(ayah: Ayah | None, *, include_spans: bool = False) -> dict | None:
            if ayah is None:
                return None
            text = ayah.text if show_tashkeel else strip_diacritics(ayah.text)
            payload: dict = {
                "surah_number": ayah.surah_number,
                "surah_name": ayah.surah_name,
                "surah_english_name": ayah.surah_english_name,
                "aya_number": ayah.aya_number,
                "text": text,
                "global_index": ayah.global_index,
            }
            if include_spans:
                payload["spans"] = find_match_spans(
                    text,
                    query,
                    whole_word=whole_word,
                    strict_letters=strict,
                    exact=exact,
                )
            return payload

        return {
            "query": query,
            "total_matches": len(results),
            "results": [
                {
                    "before": serialize_ayah(r.before),
                    "match": serialize_ayah(r.match, include_spans=True),
                    "after": serialize_ayah(r.after),
                }
                for r in results
            ],
        }


def _parse_bool(val: str | None, *, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def create_server(
    state: QuranAppState,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    shutdown_event: threading.Event | None = None,
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/meta":
                self._send_json(state.build_meta_payload())
                return

            if parsed.path == "/api/search":
                query_str = parsed.query if isinstance(parsed.query, str) else parsed.query.decode("utf-8")
                qs = urllib.parse.parse_qs(query_str)
                query = str(qs.get("q", [""])[0])
                surah_raw = str(qs.get("surah", [""])[0]).strip()
                surah: int | None = None
                if surah_raw:
                    try:
                        parsed_surah = int(surah_raw)
                        if 1 <= parsed_surah <= 114:
                            surah = parsed_surah
                    except ValueError:
                        pass

                payload = state.build_search_payload(
                    query,
                    whole_word=_parse_bool(qs.get("whole_word", [None])[0]),
                    strict=_parse_bool(qs.get("strict", [None])[0]),
                    exact=_parse_bool(qs.get("exact", [None])[0]),
                    within_surah=_parse_bool(qs.get("within_surah", [None])[0]),
                    show_tashkeel=_parse_bool(
                        qs.get("show_tashkeel", [None])[0], default=True
                    ),
                    surah=surah,
                )
                self._send_json(payload)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/shutdown":
                self._send_json({"ok": True})
                if shutdown_event is not None:
                    shutdown_event.set()
                return
            self.send_error(HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer((host, port), Handler)  # type: ignore[arg-type]


def _find_edge_executable() -> str | None:
    if sys.platform != "win32":
        return None
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return shutil.which("msedge")


def launch_gui(
    *,
    config_path: Path = DEFAULT_CONFIG_PATH,
    initial_query: str | None = None,
) -> int:
    state = QuranAppState(config_path=config_path, initial_query=initial_query)
    shutdown_event = threading.Event()
    server = create_server(state, shutdown_event=shutdown_event)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    print(f"Quran Search GUI running at {url}")

    edge_exe = _find_edge_executable()
    temp_profile: Path | None = None
    proc: subprocess.Popen[bytes] | None = None

    try:
        if edge_exe is not None:
            temp_profile = Path(tempfile.mkdtemp(prefix="quran_search_edge_"))
            proc = subprocess.Popen(
                [
                    edge_exe,
                    f"--app={url}",
                    f"--user-data-dir={temp_profile}",
                    "--window-size=1200,820",
                    "--no-first-run",
                    "--no-default-browser-check",
                ]
            )
            while not shutdown_event.is_set():
                if proc.poll() is not None:
                    break
                shutdown_event.wait(0.25)
        else:
            webbrowser.open(url)
            print("Press Ctrl+C to stop the GUI server.")
            while not shutdown_event.is_set():
                shutdown_event.wait(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        if proc is not None and proc.poll() is None:
            proc.terminate()
        if temp_profile is not None:
            shutil.rmtree(temp_profile, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(launch_gui())
