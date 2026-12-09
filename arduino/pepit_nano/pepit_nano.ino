// Programme générique Pepit pour Arduino Nano (et Wemos D1 mini, ESP8266).
//
// À téléverser une fois, sans rien y changer : la carte ne sait pas ce qui est branché.
// Toutes les broches libres sont des entrées (interrupteur, poussoir ou encodeur vers la
// masse) ; Pepit reconnaît ce qu'on actionne (page Cartes, assistant « Assigner ») et
// décide de ce que ça fait. Un écran LCD 16x2 à module I2C (adresse 0x20 à 0x27 ou 0x38 à 0x3F) est
// trouvé tout seul ; Pepit y écrit des lignes de texte.
//
// Protocole, lignes de texte sur le port série (115200 bauds) :
//   carte → Pepit   PEPIT NANO 1 entrees=2-12,14-19 ecran=i2c:27   (au démarrage, et sur « ? »)
//                   E 0000C                  état des entrées à chaque changement, et chaque
//                                            seconde : bit n = broche n actionnée (à la masse)
//   Pepit → carte   ?                        se présenter à nouveau
//                   T0 Active   Standby      ligne 0 (ou 1) de l'écran ; octet 0 : flèche ↔
//                   L 4 5 14 12 13 16        écran branché en direct (sans module I2C) : ses
//                                            broches RS, E, D4, D5, D6, D7, réglées dans Pepit
//                                            et envoyées à chaque connexion ; elles cessent
//                                            d'être des entrées. Réponse : « ECRAN direct »,
//                                            « ECRAN i2c » (module I2C présent, ignoré) ou
//                                            « ECRAN erreur » (broche impossible)
//                   S 0 4 5                  écran graphique 12864 (ST7920) en série, PSB à
//                                            la masse : ses broches RS (sélection), R/W
//                                            (données), E (horloge) ; 4 lignes de 16
//                                            caractères ; réponse « ECRAN st7920 »
//                   O 11 1                   sortie : broche 11 à 1 (LED allumée) ou 0 ; la
//                                            broche cesse d'être une entrée (LED d'un mode)
//
// Entrées : numéro = numéro de broche de l'Arduino (D2 = 2… D12 = 12, A0 = 14… A5 = 19).
// D0, D1 : le port série ; D13 : la LED de la carte ; A4, A5 : l'écran I2C s'il y en a un ;
// A6, A7 : analogiques seulement (pas utilisées).
//
// Wemos D1 mini (ESP8266) : entrée n = GPIO n, la présentation dit « carte=d1mini ».
// D3 = 0, D4 = 2, D5 = 14, D6 = 12, D7 = 13 ; D1 = 5 (SCL) et D2 = 4 (SDA) : l'écran I2C
// s'il y en a un. D0 (16, sans tirage interne) et D8 (15, tirée à la masse sur la carte)
// ne sont pas des entrées. D3 et D4 ne doivent pas être à la masse au démarrage.

#include "lcd.h"
#ifdef ESP8266
#include <ESP8266WiFi.h>
#endif

const char VERSION[] = "4";   // 2 : écrans en direct ; 3 : sorties (« O ») ; 4 : version à l'écran
#ifdef ESP8266
const uint8_t BROCHES[] = {0, 2, 4, 5, 12, 13, 14};
const uint8_t SDA_ = 4, SCL_ = 5;
const uint8_t SORTIES[] = {0, 2, 4, 5, 12, 13, 14, 15, 16};   // broches possibles pour l'écran
#define CARTE " carte=d1mini"
#else
const uint8_t BROCHES[] = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19};
const uint8_t SDA_ = 18, SCL_ = 19;          // A4, A5
const uint8_t SORTIES[] = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19};
#define CARTE ""
#endif
const uint8_t NB_BROCHES = sizeof(BROCHES);
// module I2C de l'écran : PCF8574 (0x20 à 0x27) ou PCF8574A (0x38 à 0x3F), cavaliers A0 à A2 ;
// les deux réglages d'usine les plus courants d'abord
const uint8_t ADRESSES_ECRAN[] = {0x27, 0x3F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26,
                                  0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E};
const uint8_t FLECHE[8] = {0x00, 0x04, 0x0A, 0x1F, 0x0A, 0x04, 0x00, 0x00};   // ↔ (approché)

Lcd lcd;
uint8_t ecran = 0;                // adresse I2C de l'écran, 0 : pas d'écran
bool direct = false;              // écran branché en direct (broches reçues de Pepit)
bool st7920 = false;              // écran 12864 en série (broches reçues de Pepit)
uint8_t st_cs, st_sid, st_sclk;
const uint8_t ST_LIGNES[4] = {0x80, 0x90, 0x88, 0x98};   // adresse du début de chaque ligne
bool entree[20];                  // broche utilisée comme entrée
uint32_t etat = 0xFFFFFFFF;       // dernier état envoyé (invalide au départ)
unsigned long dernier_etat = 0;
char ligne[41];                   // + 1 : fin de chaîne pour « L »
uint8_t longueur = 0;

uint8_t chercher_ecran() {
  Wire.begin();
#ifndef ESP8266
  Wire.setWireTimeout(3000, true);           // A4/A5 tenues à la masse : pas de blocage
#endif
  for (uint8_t i = 0; i < sizeof(ADRESSES_ECRAN); i++) {
    Wire.beginTransmission(ADRESSES_ECRAN[i]);
    if (Wire.endTransmission() == 0) return ADRESSES_ECRAN[i];
  }
#ifndef ESP8266
  Wire.end();
#endif
  return 0;
}

void presenter() {
  Serial.print(F("PEPIT NANO "));
  Serial.print(VERSION);
  Serial.print(F(" entrees="));
  bool premier = true;                       // plages : 2-12,14-19
  for (uint8_t i = 0; i < NB_BROCHES; i++) {
    uint8_t b = BROCHES[i];
    if (!entree[b] || (i > 0 && entree[BROCHES[i - 1]] && BROCHES[i - 1] == b - 1)) continue;
    uint8_t fin = b;
    while (fin + 1 < 20 && entree[fin + 1]) fin++;
    if (!premier) Serial.print(',');
    premier = false;
    Serial.print(b);
    if (fin > b) { Serial.print('-'); Serial.print(fin); }
  }
  Serial.print(F(" ecran="));
  if (ecran) { Serial.print(F("i2c:")); Serial.print(ecran, HEX); }
  else if (direct) Serial.print(F("direct"));
  else if (st7920) Serial.print(F("st7920"));
  else Serial.print(F("aucun"));
  Serial.print(F(CARTE));
  Serial.print('\n');
  etat = 0xFFFFFFFF;                         // renvoyer l'état aussitôt
}

uint32_t lire_entrees() {
  uint32_t e = 0;
  for (uint8_t i = 0; i < NB_BROCHES; i++) {
    uint8_t b = BROCHES[i];
    if (entree[b] && digitalRead(b) == LOW) e |= (uint32_t)1 << b;
  }
  return e;
}

void envoyer_etat(uint32_t e) {
  char texte[12];
  sprintf(texte, "E %05lX\n", (unsigned long)e);
  Serial.print(texte);
  etat = e;
  dernier_etat = millis();
}

// --- écran 12864 (ST7920) en série : octet de synchronisation, puis l'octet en deux moitiés
void st_octet(uint8_t b) {
  for (int8_t i = 7; i >= 0; i--) {
    digitalWrite(st_sid, (b >> i) & 1);
    digitalWrite(st_sclk, HIGH); delayMicroseconds(1);
    digitalWrite(st_sclk, LOW); delayMicroseconds(1);
  }
}

void st_envoyer(bool donnee, uint8_t v) {
  digitalWrite(st_cs, HIGH);
  st_octet(donnee ? 0xFA : 0xF8);
  st_octet(v & 0xF0);
  st_octet((v << 4) & 0xF0);
  digitalWrite(st_cs, LOW);
  delayMicroseconds(80);
}

char st_caractere(uint8_t c) {               // caractères du HD44780 → police du ST7920
  if (c == 0x00) return '|';                 // ↔
  if (c == 0x7E) return '>';                 // →
  if (c == 0x7F) return '<';                 // ←
  if (c == 0xDF) return 'o';                 // °
  return (c >= 32 && c < 127) ? c : '?';
}

void ecrire_ligne(uint8_t n, const char *texte, uint8_t lg) {
  if (st7920) {
    if (n > 3) return;
    st_envoyer(false, ST_LIGNES[n]);
    for (uint8_t i = 0; i < 16; i++) st_envoyer(true, i < lg ? st_caractere(texte[i]) : ' ');
    return;
  }
  if (!(ecran || direct) || n > 1) return;
  lcd.setCursor(0, n);
  for (uint8_t i = 0; i < 16; i++) lcd.write(i < lg ? (uint8_t)texte[i] : ' ');
}

bool sortie_possible(long b) {
  for (uint8_t i = 0; i < sizeof(SORTIES); i++) if (SORTIES[i] == b) return true;
  return false;
}

bool lire_broches(long *b, uint8_t n) {     // « L 4 5 14… » : n numéros de broche
  char *p = ligne + 1;
  ligne[longueur] = 0;
  for (uint8_t i = 0; i < n; i++) {
    char *fin;
    b[i] = strtol(p, &fin, 10);
    if (fin == p || !sortie_possible(b[i])) { Serial.print(F("ECRAN erreur\n")); return false; }
    p = fin;
  }
  return true;
}

void ecran_st7920() {                        // « S rs rw e » : sélection, données, horloge
  if (ecran) { Serial.print(F("ECRAN i2c\n")); return; }
  long b[3];
  if (!lire_broches(b, 3)) return;
  st_cs = b[0]; st_sid = b[1]; st_sclk = b[2];
  for (uint8_t i = 0; i < 3; i++) { entree[b[i]] = false; pinMode(b[i], OUTPUT); digitalWrite(b[i], LOW); }
  delay(50);
  st_envoyer(false, 0x30); delayMicroseconds(200);   // jeu d'instructions de base
  st_envoyer(false, 0x30); delayMicroseconds(200);
  st_envoyer(false, 0x0C);                           // affichage allumé, sans curseur
  st_envoyer(false, 0x01); delay(2);                 // effacé
  st_envoyer(false, 0x06);                           // le curseur avance
  st7920 = true; direct = false;
  Serial.print(F("ECRAN st7920\n"));
  etat = 0xFFFFFFFF;
}

void ecran_direct() {                        // « L rs e d4 d5 d6 d7 »
  if (ecran) { Serial.print(F("ECRAN i2c\n")); return; }
  long b[6];
  if (!lire_broches(b, 6)) return;
  st7920 = false;
  for (uint8_t i = 0; i < 6; i++) entree[b[i]] = false;
  lcd.beginDirect(b[0], b[1], b[2], b[3], b[4], b[5]);
  lcd.createChar(0, FLECHE);
  direct = true;
  Serial.print(F("ECRAN direct\n"));
  etat = 0xFFFFFFFF;                         // ces broches ne sont plus des entrées
}

void sortie() {                              // « O broche 0|1 » : une LED
  long b[1];
  if (!lire_broches(b, 1)) return;
  char *p = ligne + 1;                       // la valeur après le numéro de broche
  strtol(p, &p, 10);
  long v = strtol(p, NULL, 10);
  if (entree[b[0]]) {
    entree[b[0]] = false;
    etat = 0xFFFFFFFF;                       // cette broche n'est plus une entrée
  }
  pinMode(b[0], OUTPUT);
  digitalWrite(b[0], v ? HIGH : LOW);
}

void message() {                             // une ligne reçue de Pepit
  if (longueur == 1 && ligne[0] == '?') { presenter(); return; }
  if (longueur >= 2 && ligne[0] == 'L' && ligne[1] == ' ') { ecran_direct(); return; }
  if (longueur >= 2 && ligne[0] == 'S' && ligne[1] == ' ') { ecran_st7920(); return; }
  if (longueur >= 2 && ligne[0] == 'O' && ligne[1] == ' ') { sortie(); return; }
  if (longueur >= 3 && ligne[0] == 'T' && ligne[2] == ' ') {
    ecrire_ligne(ligne[1] - '0', ligne + 3, longueur - 3);
  }
}

void setup() {
#ifdef ESP8266
  WiFi.mode(WIFI_OFF);                       // pas de wifi : moins de courant
  WiFi.forceSleepBegin();
#endif
  Serial.begin(115200);
#ifdef ESP8266
  Serial.print('\n');                       // après le message de démarrage (74880 bauds)
#endif
  ecran = chercher_ecran();
  for (uint8_t i = 0; i < NB_BROCHES; i++) {
    uint8_t b = BROCHES[i];
    entree[b] = !(ecran && (b == SDA_ || b == SCL_));   // l'écran I2C
    if (entree[b]) pinMode(b, INPUT_PULLUP);
  }
  if (ecran) {
    lcd.beginI2C(ecran);
    lcd.createChar(0, FLECHE);
    char titre[17];                          // « Pepit Nano v4 » : on voit d'un coup d'œil
#ifdef ESP8266                               // s'il faut mettre la carte à jour
    snprintf(titre, sizeof(titre), "Pepit D1 mini v%s", VERSION);
#else
    snprintf(titre, sizeof(titre), "Pepit Nano v%s", VERSION);
#endif
    ecrire_ligne(0, titre, strlen(titre));
    ecrire_ligne(1, "en attente...", 13);
  }
  presenter();
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { message(); longueur = 0; }
    else if (c != '\r' && longueur < sizeof(ligne) - 1) ligne[longueur++] = c;
  }
  uint32_t e = lire_entrees();
  if (e != etat || millis() - dernier_etat > 1000) envoyer_etat(e);
}
