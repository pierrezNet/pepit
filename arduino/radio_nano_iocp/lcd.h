// Écran LCD 16x2 (contrôleur HD44780), sans bibliothèque à installer.
// Deux branchements possibles, choisis dans radio_nano_iocp.ino :
//  - LCD_I2C : petit module PCF8574 au dos de l'écran (4 fils : GND, VCC, SDA=A4, SCL=A5) ;
//  - sinon : en direct sur le Nano, en 4 bits (RS, E, D4 à D7 ; RW à la masse).
#pragma once
#include <Arduino.h>
#include <Wire.h>

class Lcd {
public:
  // module I2C : adresse 0x27 (souvent), ou 0x3F
  void beginI2C(uint8_t adresse) {
    i2c_ = true; adresse_ = adresse;
    Wire.begin();
    init_();
  }
  // en direct : broches RS, E, D4, D5, D6, D7
  void beginDirect(uint8_t rs, uint8_t e, uint8_t d4, uint8_t d5, uint8_t d6, uint8_t d7) {
    i2c_ = false;
    rs_ = rs; e_ = e; d_[0] = d4; d_[1] = d5; d_[2] = d6; d_[3] = d7;
    pinMode(rs_, OUTPUT); pinMode(e_, OUTPUT);
    for (uint8_t i = 0; i < 4; i++) pinMode(d_[i], OUTPUT);
    init_();
  }
  void clear() { commande_(0x01); delay(2); }
  void setCursor(uint8_t col, uint8_t ligne) { commande_(0x80 | (col + (ligne ? 0x40 : 0))); }
  void print(const char *texte) { while (*texte) donnee_((uint8_t)*texte++); }
  void write(uint8_t c) { donnee_(c); }
  // caractère personnalisé n (0 à 7), 8 lignes de 5 points
  void createChar(uint8_t n, const uint8_t lignes[8]) {
    commande_(0x40 | ((n & 7) << 3));
    for (uint8_t i = 0; i < 8; i++) donnee_(lignes[i]);
  }

private:
  bool i2c_ = true;
  uint8_t adresse_ = 0x27, rs_ = 0, e_ = 0, d_[4] = {0, 0, 0, 0};
  // module PCF8574 : P0 = RS, P1 = RW, P2 = E, P3 = rétroéclairage, P4..P7 = D4..D7
  static const uint8_t RS = 0x01, EN = 0x04, LUMIERE = 0x08;

  void quartet_(uint8_t q, bool donnee) {          // 4 bits de poids fort de q
    if (i2c_) {
      uint8_t octet = (q & 0xF0) | LUMIERE | (donnee ? RS : 0);
      Wire.beginTransmission(adresse_); Wire.write(octet | EN); Wire.endTransmission();
      delayMicroseconds(1);
      Wire.beginTransmission(adresse_); Wire.write(octet); Wire.endTransmission();
    } else {
      digitalWrite(rs_, donnee ? HIGH : LOW);
      for (uint8_t i = 0; i < 4; i++) digitalWrite(d_[i], (q >> (4 + i)) & 1);
      digitalWrite(e_, HIGH); delayMicroseconds(1); digitalWrite(e_, LOW);
    }
    delayMicroseconds(50);
  }
  void octet_(uint8_t o, bool donnee) { quartet_(o & 0xF0, donnee); quartet_(o << 4, donnee); }
  void commande_(uint8_t c) { octet_(c, false); }
  void donnee_(uint8_t c) { octet_(c, true); }
  void init_() {                                   // séquence de la fiche du HD44780
    delay(50);
    quartet_(0x30, false); delay(5);
    quartet_(0x30, false); delayMicroseconds(150);
    quartet_(0x30, false);
    quartet_(0x20, false);                         // mode 4 bits
    commande_(0x28);                               // 2 lignes, caractères 5x8
    commande_(0x0C);                               // écran allumé, sans curseur
    clear();
    commande_(0x06);                               // le curseur avance vers la droite
  }
};
