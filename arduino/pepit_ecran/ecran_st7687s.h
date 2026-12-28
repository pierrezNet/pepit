// Pilote de l'écran rond DFRobot 2,2" (DFR0529) : contrôleur ST7687S, 128 x 128, derrière un
// registre à décalage 74HC595. Séquence d'initialisation reprise de la bibliothèque
// DFRobot_ST7687S (licence MIT, https://github.com/DFRobot/DFRobot_ST7687S).
//
// Câblage, écran → ESP32 : VCC → 5 V, GND → GND, SPI_MOSI → 23, SPI_SCL → 18, WR → 16,
// CS → 5, RS → 4, LCK → 17.
//
// Un pilote donne : ECRAN_NOM, ECRAN_ROND, W, H, ecranInit() et
// envoyerLignes(image, y0, y1), lignes y0 à y1 comprises.
#pragma once
#include <SPI.h>
#include "soc/gpio_struct.h"

#define ECRAN_NOM "st7687s"
#define ECRAN_ROND 1
const int W = 128, H = 128;

const int PIN_MOSI = 23, PIN_SCK = 18, PIN_WR = 16, PIN_CS = 5, PIN_RS = 4, PIN_LCK = 17;
const uint32_t SPI_HZ = 16000000;      // image brouillée : revenir à 8000000
// Sens de l'image (registre MADCTL) : retournée ou en miroir, essayer 0x00, 0x80 ou 0xC0.
// La rotation se règle aussi dans Pepit (page Simulateur), sans reprogrammer.
const uint8_t ORIENTATION = 0x40;

SPIClass spi(VSPI);
spi_t* bus = nullptr;                   // le circuit SPI lui-même : écriture sans détour

static inline void haut(int pin) { GPIO.out_w1ts = (1UL << pin); }
static inline void bas(int pin) { GPIO.out_w1tc = (1UL << pin); }

static inline void octet(uint8_t b) {
  spiWriteByteNL(bus, b);                // attend la fin de l'envoi
  haut(PIN_LCK); haut(PIN_LCK);          // écritures doublées : impulsions assez longues
  bas(PIN_LCK);
  bas(PIN_WR); bas(PIN_WR);
  haut(PIN_WR);
}

void commande(uint8_t c) { bas(PIN_RS); bas(PIN_CS); octet(c); haut(PIN_CS); }
void donnee(uint8_t d) { haut(PIN_RS); bas(PIN_CS); octet(d); haut(PIN_CS); }

void commandeDonnees(uint8_t c, const uint8_t* d, int n) {
  commande(c);
  for (int i = 0; i < n; i++) donnee(d[i]);
}

void ecranInit() {
  for (int pin : {PIN_CS, PIN_RS, PIN_WR, PIN_LCK}) pinMode(pin, OUTPUT);
  haut(PIN_CS); haut(PIN_RS); haut(PIN_WR); bas(PIN_LCK);
  spi.begin(PIN_SCK, -1, PIN_MOSI, -1);
  spi.beginTransaction(SPISettings(SPI_HZ, MSBFIRST, SPI_MODE0));   // seul sur le bus
  bus = spi.bus();
  delay(120);
  // séquence de la bibliothèque DFRobot_ST7687S (begin), dans le même ordre
  commande(0xD7); donnee(0x9F);
  commande(0xE0); donnee(0x00); delay(10);
  commande(0xFA); donnee(0x01); delay(20);
  commande(0xE3); delay(20);
  commande(0xE1);
  commande(0x28);
  commande(0x11); delay(30);
  { const uint8_t d[] = {0x17, 0x01}; commandeDonnees(0xC0, d, 2); }
  commande(0x25); donnee(0x1E);
  commande(0xC3); donnee(0x03);
  commande(0xC4); donnee(0x07);
  commande(0xC5); donnee(0x01);
  commande(0xCB); donnee(0x01);
  commande(0xB7); donnee(0x00);
  commande(0xD0); donnee(0x1D);
  commande(0xB5); donnee(0x89);
  commande(0xBD); donnee(0x02);
  { const uint8_t d[] = {0x07, 0x0C, 0x0C, 0x12}; commandeDonnees(0xF0, d, 4); }
  { const uint8_t d[] = {0x33, 0x33, 0x33, 0x00, 0x33, 0x66, 0x66, 0x66};
    commandeDonnees(0xF4, d, 8); }
  commande(0x20);
  { const uint8_t d[] = {0x00, 0x7F}; commandeDonnees(0x2A, d, 2); commandeDonnees(0x2B, d, 2); }
  commande(0x3A); donnee(0x05);          // 16 bits par pixel (RGB565)
  commande(0x36); donnee(ORIENTATION);
  commande(0xB0); donnee(0x7F);
  commande(0x29);
  { const uint8_t d[] = {0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E,
                         0x10, 0x12, 0x14, 0x16, 0x18, 0x1A, 0x1C, 0x1E};
    commandeDonnees(0xF9, d, 16); }
  commande(0x29);
}

void envoyerLignes(const uint16_t* image, int y0, int y1) {
  const uint8_t cx[] = {0, W - 1};
  const uint8_t cy[] = {(uint8_t)y0, (uint8_t)y1};
  commandeDonnees(0x2A, cx, 2);
  commandeDonnees(0x2B, cy, 2);
  commande(0x2C);
  haut(PIN_RS); bas(PIN_CS);
  for (int i = y0 * W; i < (y1 + 1) * W; i++) {
    octet(image[i] >> 8);
    octet(image[i] & 0xFF);
  }
  haut(PIN_CS);
}
