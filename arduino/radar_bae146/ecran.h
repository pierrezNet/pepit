// Pilote de l'écran ST7796S (480 x 320) en parallèle 8 bits, shield au format Uno posé sur
// un Arduino Mega : RD A0, WR A1, RS A2, CS A3, RST A4 ; données D0..D7 sur les broches
// 8, 9, 2, 3, 4, 5, 6, 7. Ces broches sont éparpillées sur les ports H, E et G du Mega :
// on écrit directement dans les ports (bien plus rapide que digitalWrite).
#pragma once
#include <Arduino.h>

const int LARGEUR = 480, HAUTEUR = 320;

static inline void octet(uint8_t v) {
  PORTH = (PORTH & ~0x78) | ((v & 0x03) << 5) | ((v & 0xC0) >> 3);   // D0,D1 → H5,H6 ; D6,D7 → H3,H4
  PORTE = (PORTE & ~0x38) | ((v & 0x0C) << 2) | ((v & 0x20) >> 2);   // D2,D3 → E4,E5 ; D5 → E3
  PORTG = (PORTG & ~0x20) | ((v & 0x10) << 1);                       // D4 → G5
  PORTF &= ~0x02;                                                    // WR (A1) : impulsion
  PORTF |= 0x02;
}

static inline void commande(uint8_t c) { PORTF &= ~0x04; octet(c); PORTF |= 0x04; }  // RS = A2
static inline void donnee(uint8_t d) { octet(d); }

void ecranInit() {
  DDRH |= 0x78; DDRE |= 0x38; DDRG |= 0x20;            // bus de données en sortie
  DDRF |= 0x1F; PORTF |= 0x1F;                         // RD WR RS CS RST au repos (haut)
  PORTF &= ~0x10; delay(20); PORTF |= 0x10; delay(150);   // RST
  PORTF &= ~0x08;                                      // CS : écran sélectionné en permanence
  commande(0x01); delay(150);                          // remise à zéro logicielle
  commande(0x11); delay(150);                          // sortie de veille
  commande(0xF0); donnee(0xC3);                        // jeu de commandes étendu
  commande(0xF0); donnee(0x96);
  commande(0x36); donnee(0xE8);                        // paysage, prise USB à droite (MY MX MV BGR)
  commande(0x3A); donnee(0x55);                        // 16 bits par pixel
  commande(0xB4); donnee(0x01);
  commande(0xB6); donnee(0x80); donnee(0x02); donnee(0x3B);
  commande(0xE8); { const uint8_t d[] = {0x40, 0x8A, 0x00, 0x00, 0x29, 0x19, 0xA5, 0x33};
                    for (uint8_t v : d) donnee(v); }
  commande(0xC1); donnee(0x06);
  commande(0xC2); donnee(0xA7);
  commande(0xC5); donnee(0x18);
  commande(0xE0); { const uint8_t d[] = {0xF0, 0x09, 0x0B, 0x06, 0x04, 0x15, 0x2F, 0x54,
                                         0x42, 0x3C, 0x17, 0x14, 0x18, 0x1B};
                    for (uint8_t v : d) donnee(v); }
  commande(0xE1); { const uint8_t d[] = {0xE0, 0x09, 0x0B, 0x06, 0x04, 0x03, 0x2B, 0x43,
                                         0x42, 0x3B, 0x16, 0x14, 0x17, 0x1B};
                    for (uint8_t v : d) donnee(v); }
  commande(0xF0); donnee(0x3C);                        // fin du jeu étendu
  commande(0xF0); donnee(0x69);
  commande(0x29);                                      // affichage allumé
}

void fenetre(int x0, int y0, int x1, int y1) {
  commande(0x2A); donnee(x0 >> 8); donnee(x0); donnee(x1 >> 8); donnee(x1);
  commande(0x2B); donnee(y0 >> 8); donnee(y0); donnee(y1 >> 8); donnee(y1);
  commande(0x2C);
}

// Une couleur prête à écrire : la valeur des trois ports pour chacun de ses deux octets,
// calculée une fois (répartir les bits à chaque pixel coûtait 12 µs par pixel, mesuré le
// 2026-12-09 : 1,9 s pour effacer l'écran).
struct Couleur {
  uint8_t h1, e1, g1, h2, e2, g2;
  bool uni;                                            // deux octets égaux (noir, blanc…)
};

static inline void bus(uint8_t& h, uint8_t& e, uint8_t& g, uint8_t v) {
  h = (PORTH & ~0x78) | ((v & 0x03) << 5) | ((v & 0xC0) >> 3);
  e = (PORTE & ~0x38) | ((v & 0x0C) << 2) | ((v & 0x20) >> 2);
  g = (PORTG & ~0x20) | ((v & 0x10) << 1);
}

static inline void preparer(uint16_t c, Couleur& k) {
  bus(k.h1, k.e1, k.g1, c >> 8);
  bus(k.h2, k.e2, k.g2, c & 0xFF);
  k.uni = (c >> 8) == (c & 0xFF);
}

#define IMPULSION() do { PORTF &= ~0x02; PORTF |= 0x02; } while (0)

static inline void pixel(const Couleur& k) {
  PORTH = k.h1; PORTE = k.e1; PORTG = k.g1; IMPULSION();
  PORTH = k.h2; PORTE = k.e2; PORTG = k.g2; IMPULSION();
}

void remplir(int x, int y, int w, int h, uint16_t c) {
  if (w <= 0 || h <= 0) return;
  fenetre(x, y, x + w - 1, y + h - 1);
  Couleur k;
  preparer(c, k);
  uint32_t n = (uint32_t)w * h;
  if (k.uni) {                                         // le bus ne change pas : seules les
    PORTH = k.h1; PORTE = k.e1; PORTG = k.g1;          // impulsions d'écriture
    for (; n; n--) { IMPULSION(); IMPULSION(); }
  } else {                                             // valeurs gardées en registres
    const uint8_t h1 = k.h1, e1 = k.e1, g1 = k.g1, h2 = k.h2, e2 = k.e2, g2 = k.g2;
    for (; n; n--) {
      PORTH = h1; PORTE = e1; PORTG = g1; IMPULSION();
      PORTH = h2; PORTE = e2; PORTG = g2; IMPULSION();
    }
  }
}

void point(int x, int y, uint16_t c) {
  if (x < 0 || x >= LARGEUR || y < 0 || y >= HAUTEUR) return;
  fenetre(x, y, x, y);
  octet(c >> 8); octet(c);
}

constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3);
}
