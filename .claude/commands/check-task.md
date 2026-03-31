# Audyt skryptu zadania AI Devs 4

Audytujesz plik zadania: `$ARGUMENTS`

Przeczytaj wskazany plik i sprawdź poniższą listę. Dla każdego punktu podaj:
✅ OK / ❌ Naruszenie (z numerem linii i sugestią poprawki).

## Lista kontrolna

### 1. Import i sys.path
- [ ] Brak `sys.path.insert(0, ...)` — zbędne gdy uruchamiasz przez `python -m`
- [ ] Import `ai_devs` bez ścieżki absolutnej (powinno być `import ai_devs`)

### 2. Logging
- [ ] `logging.basicConfig(...)` skonfigurowane (w `if __name__` lub na poziomie modułu)
- [ ] `log = logging.getLogger(__name__)` zdefiniowany
- [ ] Brak `print()` — wszystkie wyjścia przez `log.info()` / `log.warning()` / `log.error()`

### 3. Wzorzec narzędzi (jeśli plik używa agenta)
- [ ] `TOOLS_REGISTRY` jest słownikiem `{name: {"schema": ..., "handler": ...}}`
- [ ] Klucze w `TOOLS_REGISTRY` zgadzają się z `schema.function.name`
- [ ] `submit_answer` tworzony przez `make_submit_tool()` (nie ręcznie)
- [ ] `run_agent(client=..., system_prompt=..., tools_registry=TOOLS_REGISTRY)` wywołany

### 4. HTTP — używaj helpery zamiast surowego requests
- [ ] Brak bezpośrednich `requests.post(VERIFY_URL, ...)` — używaj `ai_devs.send_answer()`
- [ ] Brak bezpośrednich `requests.get(url)` do znanych endpointów — używaj `ai_devs.fetch_json/csv/text/bytes()`
- [ ] Brak duplikacji logiki retry — używaj `ai_devs.hub_post_with_retry()`

### 5. Wykrywanie flagi
- [ ] Brak inline regex `re.search(r"\{FLG:[^}]+\}", ...)` — używaj `ai_devs.extract_flag(result)`

### 6. Entry point
- [ ] `if __name__ == "__main__":` z `sys.exit(0 if main() else 1)`
- [ ] `main()` zwraca `bool`
- [ ] Obsługa `KeyboardInterrupt` i ogólnego `Exception`

### 7. Hardcoded wartości
- [ ] Brak hardcoded roku (np. `CURRENT_YEAR = 2026`) — użyj `datetime.now().year`
- [ ] Stałe specyficzne dla zadania zdefiniowane na poziomie modułu (TASK, URL-e, itp.)

## Po audycie

Podaj:
1. Podsumowanie naruszeń (ile ✅ / ile ❌)
2. Dla każdego ❌ — konkretną sugestię poprawki z przykładem kodu
3. Oceń ogólnie: czy skrypt jest gotowy do produkcji?
