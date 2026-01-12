#include <ETH.h>
#include <WebServer.h>
#include <MD_Parola.h>
#include <MD_MAX72xx.h>
#include <SPI.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <WiFiUdp.h>
#include <ArduinoOTA.h>

// ---------------- Ethernet-Konfiguration (WT32-ETH01) ----------------
#define ETH_PHY_ADDR      1
#define ETH_PHY_POWER     -1  // -1 bedeutet, dass kein Power-Pin verwendet wird
#define ETH_PHY_MDC       23
#define ETH_PHY_MDIO      18
#define ETH_PHY_TYPE      ETH_PHY_LAN8720
#define ETH_CLK_MODE      ETH_CLOCK_GPIO0_IN // oder ETH_CLOCK_DEFAULT
#define PHY_RESET_PIN     16 // Wichtig für WT32-ETH01

// ---------------- OTA-Parameter ----------------
const char* otaPassword = "photo";  // ** Passwort für OTA-Updates **

// ---------------- Hardware/Typ ----------------
#define HARDWARE_TYPE MD_MAX72XX::FC16_HW
#define MAX_DEVICES   6  // je Matrix: 6 Module à 8x8

// Chip-Select Pins (anpassen falls nötig)
#define CS_PIN_1 32  // Matrix 1 (Text)
#define CS_PIN_2 33  // Matrix 2 (oben, BigNumber top)
#define CS_PIN_3 14  // Matrix 3 (unten, BigNumber bottom)

// SPI Pins
#define SPI_MOSI 17 // Pin für MOSI (Master Output Slave Input)
#define SPI_SCK  4 // Pin für SCK  (Serial Clock)
//MISO wird nicht verwendet

// ---------------- Definitionen für Timeout-Werte ----------------
#define ETH_CONNECT_TIMEOUT 15000 // Timeout für den Verbindungsaufbau in ms
#define ETH_CHECK_INTERVAL  1000  // Intervall für die Verbindungsprüfung in ms

// ---------------- Objekte ----------------
MD_Parola  ledMatrix1(HARDWARE_TYPE, CS_PIN_1, MAX_DEVICES);
MD_MAX72XX md2(HARDWARE_TYPE, CS_PIN_2, MAX_DEVICES);  // oben
MD_MAX72XX md3(HARDWARE_TYPE, CS_PIN_3, MAX_DEVICES);  // unten

// ---------------- Webserver ----------------
WebServer server(80);

// ---------------- Matrix 1 (Text) ----------------
#define BUF_SIZE 128
char     curMessage1[BUF_SIZE] = "";
int      intensity1 = 5;
uint8_t  frameDelay1 = 25;  // Scroll-Geschwindigkeit (kleiner = schneller)
uint8_t  m1_effect   = 0;   // 0=statisch, 1=scroll links, 2=scroll rechts
uint8_t  m1_alignment = 1;  // 0=links, 1=zentriert, 2=rechts

// ---------------- Matrix 2+3 (Big Number) ----------------
int intensity2 = 5;
int intensity3 = 5;

const uint8_t PANEL_WIDTH = 48;  // 6 Module * 8 Pixel

// 16px hohe Ziffern (0..9), je Zeile ein 16-Bit Muster, bit0=linkes Pixel.
// Breite des "Kerns" (leuchtende Pixel) ist 9, plus 1 Spalt als Abstand.
// ** NEUE ZIFFER DEFINITIONEN VOM BENUTZER BEREITGESTELLT **
const uint16_t DIGIT16[10][16] = {
  // Ziffer 0
  {0x0000, 0x01FE, 0x01FE, 0x0186, 0x0186, 0x0186, 0x0186, 0x0186, 0x0186, 0x0186, 0x0186, 0x0186, 0x0186, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 1
  {0x0000, 0x0030, 0x0038, 0x003C, 0x003E, 0x0030, 0x0030, 0x0030, 0x0030, 0x0030, 0x0030, 0x0030, 0x0030, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 2
  {0x0000, 0x01FE, 0x01FE, 0x0186, 0x0180, 0x0180, 0x0180, 0x01FE, 0x01FE, 0x0006, 0x0006, 0x0006, 0x0006, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 3
  {0x0000, 0x01FE, 0x01FE, 0x0180, 0x0180, 0x0180, 0x0180, 0x01F8, 0x01F8, 0x0180, 0x0180, 0x0180, 0x0180, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 4
  {0x0000, 0x00C0, 0x00E0, 0x00F0, 0x00F8, 0x00DC, 0x00CE, 0x00C6, 0x01FE, 0x01FE, 0x00C0, 0x00C0, 0x00C0, 0x00C0, 0x00C0, 0x0000},
  // Ziffer 5
  {0x0000, 0x01FE, 0x01FE, 0x0006, 0x0006, 0x0006, 0x0006, 0x01FE, 0x01FE, 0x0180, 0x0180, 0x0180, 0x0186, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 6
  {0x0000, 0x01FE, 0x01FE, 0x0186, 0x0006, 0x0006, 0x0006, 0x01FE, 0x01FE, 0x0186, 0x0186, 0x0186, 0x0186, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 7
  {0x0000, 0x01FE, 0x01FE, 0x0186, 0x01C0, 0x00E0, 0x0070, 0x0030, 0x01FE, 0x01FE, 0x0030, 0x0030, 0x0030, 0x0030, 0x0030, 0x0000},
  // Ziffer 8
  {0x0000, 0x01FE, 0x01FE, 0x0186, 0x0186, 0x0186, 0x0186, 0x01FE, 0x01FE, 0x0186, 0x0186, 0x0186, 0x0186, 0x01FE, 0x01FE, 0x0000},
  // Ziffer 9
  {0x0000, 0x01FE, 0x01FE, 0x0186, 0x0186, 0x0186, 0x0186, 0x01FE, 0x01FE, 0x0180, 0x0180, 0x0180, 0x0186, 0x01FE, 0x01FE, 0x0000},
};

const uint8_t DIGIT_WIDTH = 10; // 9 Kern + 1 Spalt
const uint8_t DIGIT_CORE  = 9;  // Leuchtbreite

// ---------------- Zusätzliche Variablen ----------------
String currentBigNumber = "";
unsigned long ipAddressDisplayTime = 5000; // 5 Sekunden

// ---------------- Hilfsfunktionen (BigNumber) ----------------

// Funktion zur Koordinaten-Abbildung.
// Diese Funktion führt die horizontale Spiegelung durch.
// Wenn x = 0 (links), wird es zu PANEL_WIDTH - 1 (rechts).
// Wenn x = PANEL_WIDTH - 1 (rechts), wird es zu 0 (links).
void mapX(int& x) {
  x = (PANEL_WIDTH - 1) - x;
}

void drawPixelTop(uint8_t x, uint8_t y, bool on) {
  if (x >= PANEL_WIDTH || y >= 8) return;
  int mapped_x = x; // Kopiere die Koordinate, um sie zu modifizieren
  mapX(mapped_x);   // Wende die horizontale Spiegelung an
  md2.setPoint(y, mapped_x, on);
}

void drawPixelBottom(uint8_t x, uint8_t y, bool on) {
  if (x >= PANEL_WIDTH || y >= 8) return;
  int mapped_x = x; // Kopiere die Koordinate, um sie zu modifizieren
  mapX(mapped_x);   // Wende die horizontale Spiegelung an
  md3.setPoint(y, mapped_x, on);
}

void clearTopBottom() {
  md2.clear();
  md3.clear();
  md2.update();
  md3.update();
}

// Zeichnet eine Ziffer ch (0..9) an xStart, 16px hoch
void drawDigit16(char ch, int xStart) {
  if (ch < '0' || ch > '9') return;
  uint8_t d = ch - '0';
  for (uint8_t row = 0; row < 16; row++) {
    // Prüfe, ob die Zeile gültig ist für die Zifferndefinition
    if (row >= 16) continue; // Sollte nicht passieren, aber zur Sicherheit
    uint16_t line = DIGIT16[d][row];
    for (uint8_t col = 0; col < DIGIT_CORE; col++) {
      bool on = (line & (1 << col)) != 0; // bit0=links
      int x = xStart + col;
      if (row < 8) drawPixelTop(x, row, on);
      else         drawPixelBottom(x, row - 8, on);
    }
    // 1px Abstand
    int sx = xStart + DIGIT_CORE;
    if (row < 8) drawPixelTop(sx, row, false);
    else         drawPixelBottom(sx, row - 8, false);
  }
}

// Zentrierte große Zahl (String) über 48px Breite
void displayBigNumber(const String& sIn) {
  String s = sIn;
  s.trim();
  // Entferne führende Nullen, es sei denn, es ist nur die Zahl '0'
  while (s.length() > 1 && s[0] == '0') {
    s.remove(0, 1);
  }

  clearTopBottom();

  int n = s.length();
  int width = n * DIGIT_WIDTH;

  if (width > PANEL_WIDTH) {
    // Clipping: Zeige nur die letzten Stellen, die reinpassen
    int maxDigits = PANEL_WIDTH / DIGIT_WIDTH;
    int startIdx = max(0, n - maxDigits);
    String sub = s.substring(startIdx);
    n = sub.length();
    int x = (PANEL_WIDTH - n * DIGIT_WIDTH) / 2;
    for (int i = 0; i < n; i++)
      drawDigit16(sub[i], x + i * DIGIT_WIDTH);
  } else {
    int x = (PANEL_WIDTH - width) / 2;
    for (int i = 0; i < n; i++)
      drawDigit16(s[i], x + i * DIGIT_WIDTH);
  }

  md2.update();
  md3.update();
}

void clearMatrices() {
  ledMatrix1.displayClear();
  md2.clear();
  md3.clear();
  md2.update();
  md3.update();
}

// Zeigt die IP-Adresse auf Matrix 1 an
void displayIPAddress() {
  IPAddress ip = ETH.localIP();
  String ipStr = String(ip[0]) + "." + String(ip[1]) + "." + String(ip[2]) + "." + String(ip[3]);
  strncpy(curMessage1, ipStr.c_str(), BUF_SIZE - 1);
  curMessage1[BUF_SIZE - 1] = '\0';

  ledMatrix1.displayClear();
  ledMatrix1.displaySuspend(false);
    
  // Textausrichtung setzen
  ledMatrix1.setTextAlignment(PA_CENTER);

  // Scroll-Effekt für die IP-Adresse
  ledMatrix1.setTextEffect(PA_SCROLL_LEFT, PA_SCROLL_LEFT);
  ledMatrix1.setSpeed(frameDelay1);
  ledMatrix1.displayScroll(curMessage1, PA_LEFT, PA_SCROLL_LEFT, frameDelay1);
}

// ---------------- HTTP-Handler ----------------

void handleSetText1() {
  String value = server.arg("value");
  strncpy(curMessage1, value.c_str(), BUF_SIZE - 1);
  curMessage1[BUF_SIZE - 1] = '\0';

  ledMatrix1.displayClear();
  ledMatrix1.displaySuspend(false);
  
  // Textausrichtung setzen
  switch (m1_alignment) {
    case 0: ledMatrix1.setTextAlignment(PA_LEFT); break;
    case 1: ledMatrix1.setTextAlignment(PA_CENTER); break;
    case 2: ledMatrix1.setTextAlignment(PA_RIGHT); break;
  }

  // Anzeigemodus wählen
  if (m1_effect == 0) { // statisch
    ledMatrix1.print(curMessage1);
  } else if (m1_effect == 1) { // scroll links
    ledMatrix1.setTextEffect(PA_SCROLL_LEFT, PA_SCROLL_LEFT);
    ledMatrix1.setSpeed(frameDelay1);
    ledMatrix1.displayScroll(curMessage1, PA_LEFT, PA_SCROLL_LEFT, frameDelay1);
  } else if (m1_effect == 2) { // scroll rechts
    ledMatrix1.setTextEffect(PA_SCROLL_RIGHT, PA_SCROLL_RIGHT);
    ledMatrix1.setSpeed(frameDelay1);
    ledMatrix1.displayScroll(curMessage1, PA_RIGHT, PA_SCROLL_RIGHT, frameDelay1);
  }

  server.send(200, "text/plain", "OK");
}

void handleSetM1Mode() {
  int val = server.arg("value").toInt();
  m1_effect = (uint8_t)val;
  server.send(200, "text/plain", "OK");
}

void handleSetM1Speed() {
  int v = server.arg("value").toInt();
  frameDelay1 = (uint8_t)constrain(v, 0, 255); // FrameDelay für MD_Parola
  ledMatrix1.setSpeed(frameDelay1);
  server.send(200, "text/plain", "OK");
}

void handleSetM1Alignment() {
  int v = server.arg("value").toInt();
  m1_alignment = (uint8_t)constrain(v, 0, 2); // 0, 1, 2
  server.send(200, "text/plain", "OK");
}

void handleSetBigNum() {
  String value = server.arg("value");
  displayBigNumber(value);
  currentBigNumber = value; // Speichern der aktuellen BigNumber
  server.send(200, "text/plain", "OK");
}

void handleSetIntensity() {
  int m = server.arg("matrix").toInt(); // 1, 2 oder 3
  int val = server.arg("value").toInt();
  val = constrain(val, 0, 15); // Intensität ist 0-15

  if (m == 1) {
    intensity1 = val;
    ledMatrix1.setIntensity(val);
  } else if (m == 2) {
    intensity2 = val;
    md2.control(MD_MAX72XX::INTENSITY, val);
  } else if (m == 3) {
    intensity3 = val;
    md3.control(MD_MAX72XX::INTENSITY, val);
  }
  server.send(200, "text/plain", "OK");
}

void handleClearMatrices() {
  clearMatrices();
  server.send(200, "text/plain", "OK");
}

// HTTP-Endpunkt zum Neustarten des ESP32
void handleRestart() {
  Serial.println("Neustart angefordert...");
  server.send(200, "text/plain", "OK");
  delay(100);
  ESP.restart();
}

// ---------------- Funktion für den Verbindungsaufbau mit Timeout ----------------
bool connectToEthernet(unsigned long timeout, unsigned long checkInterval) {
  unsigned long startTime = millis();
  while (!ETH.linkUp()) {
    Serial.print(".");
    delay(checkInterval);
    if (millis() - startTime > timeout) {
      Serial.println("\nTimeout beim Verbindungsaufbau!");
      Serial.println("Bitte überprüfe deine Ethernet-Verbindung!");
      return false; // Verbindung fehlgeschlagen
    }
  }
  return true; // Verbindung erfolgreich
}

// ---------------- Setup / Loop ----------------

void setup() {
  Serial.begin(115200);
  Serial.println("\nStarte ETH auf WT32-ETH01...");

  // SPI initialisieren
  SPI.begin(SPI_SCK, 255 /*MISO nicht verbunden*/, SPI_MOSI);
  Serial.println("SPI initialisiert.");

  // PHY-Reset-Pin konfigurieren (wichtig für WT32-ETH01)
  pinMode(PHY_RESET_PIN, OUTPUT);
  digitalWrite(PHY_RESET_PIN, HIGH); // Aktivieren (Pullup)
  delay(100); // Zusätzliche Verzögerung nach dem Setzen des Reset-Pins

  // Kurze Pause, bevor Ethernet initialisiert wird
  delay(10000);

   // Statische IP-Adresse (optional)
  //IPAddress local_IP(192, 168, 1, 177); // Beispiel-IP-Adresse
  //IPAddress gateway(192, 168, 1, 1);    // Beispiel-Gateway
  //IPAddress subnet(255, 255, 255, 0);   // Beispiel-Subnetzmaske
  //ETH.config(local_IP, gateway, subnet);

  // Deaktiviere den MAC-Filter (falls erforderlich)
  //ETH.setPhyMACFilterMode(MAC_FILTER_DISABLE);

  #if ESP_ARDUINO_VERSION_MAJOR >= 3
    // Die Argumentreihenfolge hat sich in esp32-arduino v3+ geändert
    ETH.begin(ETH_PHY_LAN8720, ETH_PHY_POWER, ETH_PHY_MDC, ETH_PHY_MDIO, PHY_RESET_PIN, ETH_CLOCK_GPIO0_IN);
  #else
    ETH.begin(ETH_PHY_ADDR, PHY_RESET_PIN, ETH_PHY_MDC, ETH_PHY_MDIO, ETH_PHY_TYPE, ETH_CLK_MODE);
  #endif
    
  delay(1500); // Zusätzliche Verzögerung nach ETH.begin()

   // Verwende eine Funktion für den Verbindungsaufbau mit Timeout
  if (!connectToEthernet(ETH_CONNECT_TIMEOUT, ETH_CHECK_INTERVAL)) {
    // Fehlerbehandlung, falls die Verbindung nicht zustande kommt
    Serial.println("\nVerbindungsaufbau fehlgeschlagen!");
    while (true); // Endlosschleife, um weiteres Ausführen zu verhindern
  }

  Serial.println("Ethernet verbunden!");
  Serial.print("IP Adresse: ");
  Serial.println(ETH.localIP());
  Serial.print("ETH MAC Adresse: ");
  Serial.println(ETH.macAddress());

    // OTA Setup
  ArduinoOTA.setHostname("MatrixDisplay");
  ArduinoOTA.setPassword(otaPassword);
  ArduinoOTA
  .onStart([]() {
    Serial.println("Start");
  })
  .onEnd([]() {
    Serial.println("\nEnd");
  })
  .onProgress([](unsigned int progress, unsigned int total) {
    Serial.printf("Progress: %u%%\r", (progress / (total / 100)));
  })
  .onError([](ota_error_t error) {
    Serial.printf("Error[%u]: ", error);
    if (error == OTA_AUTH_ERROR) Serial.println("Auth Failed");
    else if (error == OTA_BEGIN_ERROR) Serial.println("Begin Failed");
    else if (error == OTA_CONNECT_ERROR) Serial.println("Connect Failed");
    else if (error == OTA_RECEIVE_ERROR) Serial.println("Receive Failed");
    else if (error == OTA_END_ERROR) Serial.println("End Failed");
  });
  ArduinoOTA.begin();

  // Matrix 1 (Parola) initialisieren
  ledMatrix1.begin();
  ledMatrix1.setIntensity(intensity1);
  ledMatrix1.displayClear();
  
  // Textausrichtung setzen
  switch (m1_alignment) {
    case 0: ledMatrix1.setTextAlignment(PA_LEFT); break;
    case 1: ledMatrix1.setTextAlignment(PA_CENTER); break;
    case 2: ledMatrix1.setTextAlignment(PA_RIGHT); break;
  }
  Serial.println("Matrix 1 (Text) initialisiert.");

  // Matrix 2 (MD_MAX72XX) initialisieren
  md2.begin();
  md2.control(MD_MAX72XX::INTENSITY, intensity2);
  md2.clear();
  Serial.println("Matrix 2 (BigNum Top) initialisiert.");

  // Matrix 3 (MD_MAX72XX) initialisieren
  md3.begin();
  md3.control(MD_MAX72XX::INTENSITY, intensity3);
  md3.clear();
  Serial.println("Matrix 3 (BigNum Bottom) initialisiert.");

   // Zeige IP-Adresse für einige Sekunden
  displayIPAddress();
  delay(ipAddressDisplayTime);
  clearMatrices();

  // HTTP-Routen einrichten
  server.on("/set_text1",     HTTP_GET, handleSetText1);     // ?value=Hallo
  server.on("/set_m1_mode",   HTTP_GET, handleSetM1Mode);   // ?value=0|1|2
  server.on("/set_m1_speed",  HTTP_GET, handleSetM1Speed);  // ?value=25
  server.on("/set_m1_alignment", HTTP_GET, handleSetM1Alignment); // ?value=0|1|2
  server.on("/set_bignum",    HTTP_GET, handleSetBigNum);    // ?value=1234
  server.on("/set_intensity", HTTP_GET, handleSetIntensity); // ?matrix=1|2|3&value=0..15
  server.on("/clear_matrices", HTTP_GET, handleClearMatrices); // Löschen der Matrizen
   server.on("/restart",       HTTP_GET, handleRestart);       // Neustart
  server.begin();
  Serial.println("HTTP-Server gestartet.");
}

void loop() {
  server.handleClient(); // Verarbeitet eingehende HTTP-Anfragen
   ArduinoOTA.handle();
  ledMatrix1.displayAnimate();
}