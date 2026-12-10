# ORNO XIRAN Local — instrukcja

Integracja Home Assistant do lokalnego odbioru obrazu i dźwięku z domofonu
ORNO XIRAN. Instaluje się przez **HACS jako integrację**. Nie wymaga osobnego
dodatku Supervisor ani zewnętrznego go2rtc.

To pierwsza wersja eksperymentalna, przetestowana na jednym OR-VID-MA-1079/B.
Działają lokalny obraz H.264, odbiór audio oraz encje połączenia i rozdzielczości.
W wersji 0.2 beta dodano lokalną encję dzwonka i opcjonalne otwieranie przez DP 148.
**Test fizycznego przycisku i przekaźnika pozostaje do wykonania. Mówienie do bramki
wymaga jeszcze przechwycenia protokołu oryginalnej aplikacji.**
Nie potwierdzono też działania po ponownym uruchomieniu urządzenia bez internetu.

## Instalacja

Wymagany jest HA 2026.10.4 lub nowszy na Linux amd64 lub arm64.
Monitor musi być dostępny z HA po prywatnym adresie IPv4: TCP 6668 i ruch UDP
między tymi urządzeniami. Wykrywanie IP korzysta dodatkowo z UDP 6666/6667.

1. Wejdź w **HACS → ⋮ → Repozytoria niestandardowe**.
2. Dodaj `https://github.com/michalmie/ha-orno-xiran-local`, typ **Integracja**.
3. Zainstaluj **ORNO XIRAN Local** i uruchom ponownie HA.
4. Wybierz **Ustawienia → Urządzenia i usługi → Dodaj integrację → ORNO XIRAN Local**.

HACS pobiera paczkę wydania `orno_xiran_local.zip`, zawierającą gotowe programy
dla obu architektur. Zwykły plik ZIP z kodem źródłowym nie zawiera tych programów.
Przy ręcznej instalacji rozpakuj paczkę wydania do
`/config/custom_components/orno_xiran_local/` i uruchom ponownie HA.

## Konfiguracja

Kreator oferuje dwa sposoby konfiguracji:

- **Pobierz klucze z konta Tuya:** jednorazowe logowanie, wybór urządzenia i adresu
  w LAN. Hasło konta, ciasteczka oraz sesja pozostają tylko w pamięci podczas
  konfiguracji. Region EU jest przetestowany; inne regiony są eksperymentalne.
- **Mam już klucze urządzenia:** podaj Device ID, Local Key, hasło P2P i UID konta.
  Ten tryb nie wykonuje zapytań do chmury. Dla przetestowanego XIRAN użyj protokołu 3.3.

**Hasło P2P różni się od Local Key oraz hasła konta Tuya.** Sam Local Key nie wystarczy.
Przed zapisaniem konfiguracji integracja sprawdza rzeczywisty odbiór obrazu H.264.
Jeśli IP nie zostanie wykryte, wpisz je ręcznie. Zalecana jest rezerwacja adresu w DHCP.
Przy zmianie IP wybierz **Zmień konfigurację**. Puste pola kluczy zachowają dotychczasowe
wartości. Opcje integracji pozwalają wyłączyć odbiór audio.

Dodaj utworzoną kamerę do standardowej karty kamery HA. Odtwarzanie audio zależy
od przeglądarki i odtwarzacza strumienia w HA. Połączenie jest uruchamiane na
żądanie podglądu, zdjęcia lub nagrania. Odbiornik zwalnia monitor 5 sekund po odłączeniu
ostatniego odbiorcy; HA może utrzymywać strumień przez około 30 sekund po
zamknięciu podglądu. Wyłącz wstępne ładowanie strumienia kamery. W trybie
czuwania czujnik połączenia jest wyłączony, a kamerę nadal można otworzyć.

## Nagrywanie po naciśnięciu dzwonka

W **ORNO XIRAN Local → Konfiguruj** włącz **Nagrywaj po naciśnięciu dzwonka**
i ustaw **Długość nagrania (sekundy)**. Nagrywanie jest domyślnie wyłączone,
a domyślna długość klipu to 30 sekund. Gdy domofon prześle lokalne zdarzenie
dzwonka, Home Assistant uruchamia kamerę na żądanie. Akcja `camera.record`
zapisuje plik MP4 z datą i godziną w katalogu multimediów Home Assistant, zwykle
`/media`. Nagrania można odtworzyć w **Multimedia → Moje multimedia**. Karta SD
nie jest potrzebna.

Kolejne naciśnięcia w trakcie nagrania aktualizują encję zdarzenia dzwonka.
Nagrania pozostają na dysku do czasu usunięcia.

## Otwieranie osobnej bramy z monitora

1. W **ORNO XIRAN Local → Konfiguruj** włącz opcję **Steruj osobną bramą**.
2. Jako źródło wybierz **Brama 2 przez LAN**. Integracja korzysta z istniejącego
   połączenia z monitorem. Trzy dotknięcia ikony na testowanym OR-VID-MA-1079/B
   dały trzy lokalne impulsy DP 233. Inne modele i wersje oprogramowania mogą
   raportować inaczej.
3. Wybierz bramę (`cover`), przełącznik impulsowy (`switch`), przycisk (`button`)
   lub skrypt (`script`).

Jeśli wybierzesz przełącznik impulsowy i jego urządzenie ma dokładnie jeden
kontaktron bramy garażowej, integracja dobierze go automatycznie. W pozostałych
przypadkach wybierz czujnik położenia w następnym kroku. Czujnik musi zgłaszać
`off` przy fizycznie zamkniętej bramie. Integracja wyzwala ruch tylko w tym stanie
i przez dziesięć sekund od wysłania impulsu pomija powtórzenia. Dla pozostałych
typów celu obowiązuje odstęp dwóch sekund. Opcja otwierania jest domyślnie wyłączona.

Jeśli czujnik położenia działa niepewnie, możesz zaznaczyć **Przełącz bez
sprawdzania położenia bramy** w formularzu wyboru celu. Impuls może otworzyć,
zatrzymać lub zamknąć bramę zależnie od jej położenia. Nadal obowiązuje odstęp
dziesięciu sekund między impulsami.

Jeśli korzystasz już z modułu podłączonego do styku monitora, wybierz
**Zewnętrzny czujnik styku** i wskaż jego `binary_sensor`. Domyślne wyzwolenie
to `off` → `on`. Odwróć je, jeśli naciśnięcie zmienia stan z `on` na `off`.
Po zmianie identyfikatora czujnika przeładuj integrację.
[Instrukcja ORNO, str. 4–9](https://files.orno.pl/support/ManualsUserPDF/ORNO/PL/OR-VID-MA-1079_manual_PL.pdf#page=4)

## Tryb lokalny i ograniczenia

Po pobraniu kluczy odbiornik używa wyłącznie prywatnego adresu urządzenia. Nie
łączy się z API Tuya i nie korzysta z przekaźnika chmurowego. Strumień RTSP jest
dostępny tylko wewnątrz HA przez losowy adres na interfejsie loopback.
Programy odbiornika są częścią wydania, bez pobierania przy uruchomieniu.

Przeprowadzone testy potwierdzają lokalny transport przy włączonym dostępie
urządzenia do internetu. Pełny test z blokadą WAN po restarcie monitora, trwałość
kluczy, lokalne zdarzenia dzwonka i mówienie pozostają do sprawdzenia lub wdrożenia.
Obecna wersja nie zastąpi automatyzacji powiadomień o naciśnięciu przycisku.

Klucze urządzenia są zapisywane w standardowej konfiguracji HA. Chroń konfigurację
i kopie zapasowe. Diagnostyka tej integracji nie zawiera kluczy, IP, Device ID ani
adresu strumienia.

Usunięcie wpisu integracji zatrzymuje jej odbiornik. Następnie możesz usunąć kod
w HACS i uruchomić ponownie HA. Nie powoduje to resetu ani rozparowania domofonu.

Instrukcje tworzenia wydania i publikacji: [CONTRIBUTING.md](../CONTRIBUTING.md).
Pełna dokumentacja i informacje o licencjach: [README.md](../README.md).

## Wersja 0.2 beta

Lokalna encja zdarzenia dzwonka używa raportów DP 154, bez przekazywania zdjęć
i adresów do chmury do atrybutów encji. Nasłuch utrzymuje osobne połączenie
sterujące w LAN i nie uruchamia podglądu. Otwieranie lokalne jest domyślnie
wyłączone. Opcja w ustawieniach tworzy przycisk DP 148; włącz ją dopiero przy
możliwości nadzorowania furtki. Nie wykonano fizycznego otwarcia podczas prac.
Dotychczasowy przycisk Tuya pozostaje dostępny do czasu weryfikacji przekaźnika.
