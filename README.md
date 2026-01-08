# WLED 3D Hand Control

Aplikacja do kontroli lampy LED (WLED) za pomocą gestów dłoni. System wykorzystuje MediaPipe do wykrywania dłoni i mapowania pozycji na kolory LED w przestrzeni 3D.

## Funkcje

- 🎨 **Kontrola gestami** - Kontroluj kolory LED za pomocą ruchów dłoni
- 🌈 **Tryby kontroli**:
  - **Freemode** - Bezpośrednia kontrola kolorów gestami
  - **WLED Effects** - Kontrola efektów WLED gestami
  - **ICU** - Animacja fal wyzwalana machaniem
- 📐 **Geometria 3D** - Mapowanie pozycji dłoni na LED w przestrzeni 3D
- 🚀 **Real-time** - Płynna komunikacja z WLED przez WebSocket i REST API
- 🎥 **Podgląd kamery** - Wizualizacja wykrywania dłoni

## Wymagania

- Python 3.8+
- WLED urządzenie (ESP8266/ESP32)
- Kamera (opcjonalnie, dla kontroli gestami)

## Instalacja

1. Sklonuj repozytorium:
```bash
git clone https://github.com/yoobzz/icucontrol.git
cd icucontrol
```

2. Zainstaluj zależności:
```bash
python3 -m venv venv
source venv/bin/activate  # Na Windows: venv\Scripts\activate
pip install -r requirements.txt
```

3. Pobierz model MediaPipe:
```bash
# Model jest już w katalogu models/
# Jeśli potrzebujesz nowy, pobierz z:
# https://developers.google.com/mediapipe/solutions/vision/hand_landmarker
```

## Uruchomienie

```bash
python3 wled_server.py --geometry my_pyramid_94 --wled-host 192.168.0.164 --websocket --port 8080 --hand-detection
```

### Parametry

- `--geometry NAME` - Nazwa geometrii (domyślnie: my_pyramid_94)
- `--wled-host HOST` - Adres IP urządzenia WLED (domyślnie: 192.168.1.100)
- `--websocket` - Włącz komunikację WebSocket z WLED
- `--port PORT` - Port serwera web (domyślnie: 8080)
- `--hand-detection` - Włącz wykrywanie dłoni

## Struktura projektu

```
led/
├── wled_server.py          # Główny serwer Flask-SocketIO
├── wled_client.py          # Klient WLED (REST API + WebSocket)
├── hand_detector.py        # Wykrywanie dłoni i gestów (MediaPipe)
├── geometry_engine.py      # Silnik geometrii 3D
├── geometries/             # Definicje geometrii
│   ├── my_pyramid_94.py   # Geometria piramidy (94 LED)
│   └── ...
├── static/                 # Frontend
│   ├── pro.html           # Główna strona kontrolna
│   └── camera.html        # Podgląd kamery
├── models/                 # Modele MediaPipe
│   └── hand_landmarker.task
└── requirements.txt        # Zależności Python
```

## Tryby kontroli

### Freemode
Bezpośrednia kontrola kolorów LED za pomocą pozycji dłoni w przestrzeni 3D. Szybkie rozczepienie palców wyzwala płynną zmianę koloru/gradientu.

### WLED Effects
Kontrola efektów WLED gestami. Zmiana liczby palców zmienia efekt.

### ICU
Animacja wyzwalana machaniem dłonią:
1. Machnięcie aktywuje animację
2. Gradient płynie z każdej krawędzi do góry
3. "Rozbryzg" na szczycie
4. Płynący gradient w tle
5. Kolejne machnięcie resetuje animację

## Konfiguracja geometrii

Geometrie są definiowane w plikach Python w katalogu `geometries/`. Przykład:

```python
geometry = {
    "name": "My Pyramid",
    "total_leds": 94,
    "edges": [
        {"start": [0, 0, 0], "end": [1, 0, 0], "leds": 32},
        {"start": [1, 0, 0], "end": [0.5, 1, 0], "leds": 31},
        {"start": [0.5, 1, 0], "end": [0, 0, 0], "leds": 31},
    ]
}
```

## Dokumentacja

- `ARCHITECTURE.md` - Szczegółowa architektura systemu
- `WLED_GUIDE.md` - Przewodnik integracji z WLED

## Rozwiązywanie problemów

**Serwer nie startuje**
- Sprawdź czy port nie jest zajęty: `lsof -i :8080`
- Sprawdź czy wszystkie zależności są zainstalowane

**WLED nie odpowiada**
- Sprawdź adres IP urządzenia WLED
- Sprawdź połączenie sieciowe
- Sprawdź logi serwera

**Wykrywanie dłoni nie działa**
- Sprawdź czy kamera jest dostępna
- Sprawdź czy model MediaPipe jest w katalogu `models/`
- Sprawdź logi w konsoli przeglądarki

## Licencja

MIT
