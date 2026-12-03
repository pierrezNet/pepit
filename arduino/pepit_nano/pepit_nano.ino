// Programme générique Pepit pour Arduino Nano.
//
// À téléverser une fois, sans rien y changer : la carte ne sait pas ce qui est branché.
// Toutes les broches libres sont des entrées (interrupteur, poussoir ou encodeur vers la
// masse) ; Pepit reconnaît ce qu'on actionne (page Cartes, assistant « Assigner ») et
// décide de ce que ça fait. Un écran LCD 16x2 à module I2C (adresse 0x27 ou 0x3F) est
// trouvé tout seul ; Pepit y écrit des lignes de texte.
//
// Protocole, lignes de texte sur le port série (115200 bauds) :
//   carte → Pepit   PEPIT NANO 1 entrees=2-12,14-19 ecran=i2c:27   (au démarrage, et sur « ? »)
//                   E 0000C                  état des entrées à chaque changement, et chaque
//                                            seconde : bit n = broche n actionnée (à la masse)
//   Pepit → carte   ?                        se présenter à nouveau
//                   T0 Active   Standby      ligne 0 (ou 1) de l'écran ; octet 0 : flèche ↔
//
// Entrées : numéro = numéro de broche de l'Arduino (D2 = 2… D12 = 12, A0 = 14… A5 = 19).
// D0, D1 : le port série ; D13 : la LED de la carte ; A4, A5 : l'écran I2C s'il y en a un ;
// A6, A7 : analogiques seulement (pas utilisées).

#include "lcd.h"

const char VERSION[] = "1";
const uint8_t BROCHES[] = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19};
const uint8_t NB_BROCHES = sizeof(BROCHES);
const uint8_t ADRESSES_ECRAN[] = {0x27, 0x3F};
const uint8_t FLECHE[8] = {0x00, 0x04, 0x0A, 0x1F, 0x0A, 0x04, 0x00, 0x00};   // ↔ (approché)

Lcd lcd;
uint8_t ecran = 0;                // adresse I2C de l'écran, 0 : pas d'écran
bool entree[20];                  // broche utilisée comme entrée
uint32_t etat = 0xFFFFFFFF;       // dernier état envoyé (invalide au départ)
unsigned long dernier_etat = 0;
char ligne[40];
uint8_t longueur = 0;

uint8_t chercher_ecran() {
  Wire.begin();
  Wire.setWireTimeout(3000, true);           // A4/A5 tenues à la masse : pas de blocage
  for (uint8_t i = 0; i < sizeof(ADRESSES_ECRAN); i++) {
    Wire.beginTransmission(ADRESSES_ECRAN[i]);
    if (Wire.endTransmission() == 0) return ADRESSES_ECRAN[i];
  }
  Wire.end();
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
  else Serial.print(F("aucun"));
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

void ecrire_ligne(uint8_t n, const char *texte, uint8_t lg) {
  if (!ecran || n > 1) return;
  lcd.setCursor(0, n);
  for (uint8_t i = 0; i < 16; i++) lcd.write(i < lg ? (uint8_t)texte[i] : ' ');
}

void message() {                             // une ligne reçue de Pepit
  if (longueur == 1 && ligne[0] == '?') { presenter(); return; }
  if (longueur >= 3 && ligne[0] == 'T' && ligne[2] == ' ') {
    ecrire_ligne(ligne[1] - '0', ligne + 3, longueur - 3);
  }
}

void setup() {
  Serial.begin(115200);
  ecran = chercher_ecran();
  for (uint8_t i = 0; i < NB_BROCHES; i++) {
    uint8_t b = BROCHES[i];
    entree[b] = !(ecran && (b == 18 || b == 19));   // A4, A5 : l'écran I2C
    if (entree[b]) pinMode(b, INPUT_PULLUP);
  }
  if (ecran) {
    lcd.beginI2C(ecran);
    lcd.createChar(0, FLECHE);
    ecrire_ligne(0, "Pepit Nano", 10);
    ecrire_ligne(1, "en attente...", 13);
  }
  presenter();
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { message(); longueur = 0; }
    else if (c != '\r' && longueur < sizeof(ligne)) ligne[longueur++] = c;
  }
  uint32_t e = lire_entrees();
  if (e != etat || millis() - dernier_etat > 1000) envoyer_etat(e);
}
