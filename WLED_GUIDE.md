# 🎨 WLED Integration Guide

## Bezpośrednia integracja z WLED - bez LedFX!

Ten przewodnik pokazuje jak używać wizualizacji 3D bezpośrednio z WLED, omijając całkowicie LedFX.

---

## ⚡ Quick Start

### 1. Zainstaluj dodatkową bibliotekę

```bash
source venv/bin/activate
pip install websocket-client
```

### 2. Znajdź IP swojego WLED

- Otwórz aplikację WLED lub interfejs web
- Sprawdź IP (np. `192.168.1.100`)

### 3. Uruchom z WLED

```bash
python3 wled_server.py --geometry pyramid --wled-host 192.168.1.100 --port 8080
```

### 4. Otwórz przeglądarkę

**http://localhost:8080/simple.html**

---

## 🎮 Tryby działania

### Tryb 1: Demo (bez WLED)

```bash
python3 wled_server.py --demo --port 8080
```

- Tęczowy efekt testowy
- Nie wymaga WLED
- Dobry do testowania geometrii

### Tryb 2: WLED REST API (prosty)

```bash
python3 wled_server.py --geometry pyramid --wled-host 192.168.1.100 --port 8080
```

- Pobiera kolory z WLED co klatkę
- Działa zawsze
- ~30-60 FPS

### Tryb 3: WLED WebSocket (najlepszy)

```bash
python3 wled_server.py --geometry pyramid --wled-host 192.168.1.100 --websocket --port 8080
```

- Real-time streaming
- Najlepsza wydajność
- Wymaga włączonego WebSocket w WLED

---

## 🔧 Konfiguracja WLED

### Podstawowa konfiguracja

1. **Otwórz WLED** (http://[IP-WLED])
2. **Config** → **LED Preferences**
3. Ustaw liczbę LEDów (musi zgadzać się z geometrią!)
4. **Save**

### Włączenie WebSocket (opcjonalne, ale zalecane)

1. **Config** → **Sync Interfaces**
2. Znajdź **WebSocket**
3. Upewnij się że jest włączony
4. **Save**

---

## 📋 Pełne opcje

```bash
python3 wled_server.py [opcje]

Opcje:
  --geometry NAME        Geometria (pyramid, cube, helix, star, octahedron)
  --wled-host IP         IP adres WLED (default: 192.168.1.100)
  --wled-port PORT       Port WLED (default: 80)
  --port PORT            Port serwera web (default: 5000)
  --fps FPS              Klatki na sekundę (default: 60)
  --demo                 Tryb demo bez WLED
  --websocket            Użyj WebSocket (real-time)
  --debug                Debug logging
```

---

## 🎨 Przykłady użycia

### Przykład 1: Piramida z WLED na 192.168.1.50

```bash
python3 wled_server.py \
  --geometry pyramid \
  --wled-host 192.168.1.50 \
  --websocket \
  --port 8080
```

### Przykład 2: Kostka, 30 FPS, debug

```bash
python3 wled_server.py \
  --geometry cube \
  --wled-host 192.168.1.100 \
  --fps 30 \
  --debug
```

### Przykład 3: Helix w trybie demo

```bash
python3 wled_server.py \
  --geometry helix \
  --demo \
  --port 8080
```

---

## 🏗️ Dopasowanie do fizycznego układu

### Krok 1: Policz LEDy

Sprawdź ile LEDów masz na stripie (np. 120)

### Krok 2: Zmierz geometrię

Dla piramidy:
- Długość podstawy
- Wysokość
- Jak LEDy są rozłożone

### Krok 3: Stwórz geometrię

Edytuj `geometries/my_pyramid.py`:

```python
geometry = {
    "name": "Moja Piramida",
    "total_leds": 120,  # Twoja liczba
    "edges": [
        # Podstawa - 80 LEDów (po 20 na krawędź)
        {"start": [0, 0, 0], "end": [1, 0, 0], "leds": 20},
        {"start": [1, 0, 0], "end": [1, 0, 1], "leds": 20},
        {"start": [1, 0, 1], "end": [0, 0, 1], "leds": 20},
        {"start": [0, 0, 1], "end": [0, 0, 0], "leds": 20},
        
        # Do wierzchołka - 40 LEDów (po 10 na krawędź)
        {"start": [0, 0, 0], "end": [0.5, 1.2, 0.5], "leds": 10},
        {"start": [1, 0, 0], "end": [0.5, 1.2, 0.5], "leds": 10},
        {"start": [1, 0, 1], "end": [0.5, 1.2, 0.5], "leds": 10},
        {"start": [0, 0, 1], "end": [0.5, 1.2, 0.5], "leds": 10},
    ]
}
```

### Krok 4: Ustaw WLED

1. **WLED Config** → **LED Preferences**
2. **Length**: 120 (twoja liczba)
3. **Save & Reboot**

### Krok 5: Uruchom

```bash
python3 wled_server.py --geometry my_pyramid --wled-host [TWOJE-IP] --websocket --port 8080
```

---

## 🎭 Kontrola WLED z poziomu kodu

Możesz też sterować WLED z Python:

```python
from wled_client import WLEDClient

# Połącz
wled = WLEDClient(host="192.168.1.100")
wled.connect()

# Ustaw kolor
wled.set_color(255, 0, 0)  # Czerwony

# Ustaw efekt
wled.set_effect(effect_id=1, speed=128, intensity=200)

# Jasność
wled.set_brightness(200)
```

### Popularne efekty WLED:

| ID | Efekt |
|----|-------|
| 0 | Solid (jednolity kolor) |
| 1 | Blink (miganie) |
| 2 | Breathe (pulsowanie) |
| 9 | Rainbow |
| 10 | Rainbow Cycle |
| 11 | Scan |
| 12 | Theater Chase |
| 45 | Fire 2012 |

---

## 🐛 Troubleshooting

### Problem: "Could not connect to WLED"

**Rozwiązania:**
1. Sprawdź czy WLED działa: `ping 192.168.1.100`
2. Otwórz w przeglądarce: `http://192.168.1.100`
3. Sprawdź czy IP jest poprawny
4. Upewnij się że jesteś w tej samej sieci

### Problem: "LED count mismatch"

WLED ma inną liczbę LEDów niż geometria.

**Rozwiązanie:**
- Zmień w WLED: Config → LED Preferences → Length
- LUB zmień w geometrii: `total_leds` i liczby w `edges`

### Problem: Kolory się nie aktualizują

WebSocket może nie działać.

**Rozwiązanie:**
1. Uruchom BEZ `--websocket` (użyje REST API)
2. Lub sprawdź w WLED: Config → Sync → WebSocket enabled

### Problem: Niska wydajność

**Rozwiązania:**
- Zmniejsz FPS: `--fps 30`
- Użyj WebSocket: `--websocket`
- Uprość geometrię (mniej LEDów)

---

## 🎯 Porównanie: WLED vs LedFX

### WLED (ta integracja)

✅ **Zalety:**
- Prosta konfiguracja
- Działa od razu
- Wbudowane efekty
- WebSocket real-time
- Stabilne

❌ **Wady:**
- Mniej zaawansowanych efektów niż LedFX
- Ograniczone możliwości programowania

### LedFX (poprzednia opcja)

✅ **Zalety:**
- Zaawansowane efekty audio-reaktywne
- Więcej opcji konfiguracji
- Powerful effect engine

❌ **Wady:**
- Trudniejsza konfiguracja
- Wymaga więcej zasobów
- API nie zawsze dostępne

---

## 🚀 Zaawansowane: Custom efekty

Możesz dodać własne efekty w `wled_client.py`:

```python
class WLEDDemoGenerator:
    def get_colors_custom(self) -> List[Tuple[int, int, int]]:
        """Twój własny efekt."""
        colors = []
        for i in range(self.led_count):
            # Twoja logika
            r = int(math.sin(i * 0.1 + self.time) * 127 + 128)
            g = 0
            b = 255
            colors.append((r, g, b))
        self.time += 0.05
        return colors
```

---

## 📊 Status i monitoring

### Sprawdź status API:

```bash
curl http://localhost:8080/api/status
```

Zwraca:
```json
{
  "geometry_loaded": true,
  "wled_connected": true,
  "demo_mode": false,
  "fps": 60,
  "led_count": 120
}
```

### Live logs:

```bash
python3 wled_server.py --debug --geometry pyramid --wled-host 192.168.1.100
```

---

## 🎉 Gotowe!

Teraz masz:
- ✅ Bezpośrednią integrację z WLED
- ✅ Real-time 3D preview
- ✅ Proste API do sterowania
- ✅ WebSocket dla najlepszej wydajności

**Uruchom:**
```bash
python3 wled_server.py --geometry pyramid --wled-host [TWOJE-IP] --websocket --port 8080
```

**Otwórz:** http://localhost:8080/simple.html

**Enjoy!** 🎨✨



