// Boîte radio COM1 pour Pepit, sur Arduino Nano relié par le câble USB.
// Écran LCD 16x2 : fréquences active et attente ; trois encodeurs avec poussoir.
//
// Protocole IOCP de SIOC, sur le port série (115200 bauds), une ligne par message :
//   la carte annonce ce qu'elle veut recevoir    Arn.Inicio:1:2:
//   Pepit envoie les valeurs (kHz)                Arn.Resp:1=118000:2=127715:
//   la carte envoie ses entrées                   Arn.Resp:11=2:    (2 crans, sens horaire)
//                                                 Arn.Resp:13=1:    (appui ; 13=0 au relâché)
// Variables : 1 fréquence active, 2 attente ; 11 encodeur 1 (MHz), 12 encodeur 2 (kHz) ;
// 13 poussoir de l'encodeur 1 ou 2 (échange) ; 14, 15 encodeur 3 et son poussoir (libres).
// Ce que fait chaque entrée se règle côté Pepit : config/avions/exemple-radio-usb/radio.yaml.
//
// Compiler et téléverser (Pepit fermé : il occupe le port série) :
//   pio run -t upload            (Nano récent)
//   pio run -e nano_ancien -t upload   (clone avec l'ancien chargeur : « not in sync »)

#include "lcd.h"

// ---------------------------------------------------------------- à adapter au câblage
#define LCD_I2C 1                  // 1 : module I2C au dos de l'écran ; 0 : écran en direct
const uint8_t LCD_ADRESSE = 0x27;  // module I2C : 0x27, sinon essayer 0x3F
// écran en direct (LCD_I2C 0) : RS, E, D4, D5, D6, D7
const uint8_t LCD_BROCHES[6] = {12, 11, A0, A1, A2, A3};

// encodeurs : broches CLK (A), DT (B), SW (poussoir) ; variables IOCP envoyées
struct Encodeur {
  uint8_t a, b, sw;
  int var_crans, var_poussoir;
};
Encodeur encodeurs[3] = {
  {2, 3, 4, 11, 13},               // encodeur 1 : MHz ; poussoir : échange
  {5, 6, 7, 12, 13},               // encodeur 2 : kHz ; poussoir : échange aussi
  {8, 9, 10, 14, 15},              // encodeur 3 : libre (mode pilote automatique, plus tard)
};
const int8_t TRANSITIONS_PAR_CRAN = 4;   // module KY-040 : 4 ; certains encodeurs : 2
const bool INVERSER_SENS = false;        // true si tourner à droite fait descendre

// ---------------------------------------------------------------- état
Lcd lcd;
long active = -1, attente = -1;          // kHz ; -1 : pas encore reçu
bool affichage_a_refaire = true;
unsigned long derniere_reception = 0, derniere_annonce = 0, dernier_envoi = 0;
bool recu = false;
char ligne[72];
uint8_t longueur = 0;

uint8_t etat_ab[3];                      // dernier état des deux broches de chaque encodeur
int8_t quarts[3];                        // transitions accumulées
int crans[3];                            // crans pas encore envoyés
bool appuye[3];
unsigned long changement_bouton[3];

// table des transitions en quadrature : ancien état (2 bits) * 4 + nouvel état
const int8_t QUADRATURE[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
const uint8_t FLECHE[8] = {0x00, 0x04, 0x0A, 0x1F, 0x0A, 0x04, 0x00, 0x00};   // ↔ (approché)

void annoncer() {
  Serial.print(F("Arn.Inicio:1:2:\n"));
  derniere_annonce = millis();
}

void envoyer(int var, long valeur) {
  Serial.print(F("Arn.Resp:"));
  Serial.print(var);
  Serial.print('=');
  Serial.print(valeur);
  Serial.print(F(":\n"));
}

void frequence(char *dest, long khz) {   // 118000 -> « 118.000 »
  if (khz < 0) { strcpy(dest, "---.---"); return; }
  sprintf(dest, "%3ld.%03ld", (khz / 1000) % 1000, khz % 1000);
}

void afficher() {
  char a[8], s[8];
  frequence(a, active);
  frequence(s, attente);
  lcd.setCursor(0, 0);
  lcd.print("Active   Standby");
  lcd.setCursor(0, 1);
  lcd.print(a);
  lcd.write(0);                          // flèche (caractère personnalisé 0)
  lcd.print(" ");
  lcd.print(s);
  affichage_a_refaire = false;
}

void lire_message() {                    // « Arn.Resp:1=118000:2=127715: » ou « Arn.Vivo: »
  ligne[longueur] = 0;
  if (strncmp(ligne, "Arn.Vivo:", 9) == 0) {
    Serial.print(F("Arn.Vivo:\n"));
    derniere_reception = millis();
    return;
  }
  if (strncmp(ligne, "Arn.Resp:", 9) != 0) return;
  recu = true;
  derniere_reception = millis();
  char *p = ligne + 9;
  while (*p) {
    char *egal = strchr(p, '=');
    char *fin = strchr(p, ':');
    if (!egal || !fin || egal > fin) break;
    int var = atoi(p);
    long valeur = atol(egal + 1);
    if (var == 1 && valeur != active) { active = valeur; affichage_a_refaire = true; }
    if (var == 2 && valeur != attente) { attente = valeur; affichage_a_refaire = true; }
    p = fin + 1;
  }
}

void setup() {
  Serial.begin(115200);
#if LCD_I2C
  lcd.beginI2C(LCD_ADRESSE);
#else
  lcd.beginDirect(LCD_BROCHES[0], LCD_BROCHES[1], LCD_BROCHES[2], LCD_BROCHES[3],
                  LCD_BROCHES[4], LCD_BROCHES[5]);
#endif
  lcd.createChar(0, FLECHE);
  for (uint8_t i = 0; i < 3; i++) {
    pinMode(encodeurs[i].a, INPUT_PULLUP);
    pinMode(encodeurs[i].b, INPUT_PULLUP);
    pinMode(encodeurs[i].sw, INPUT_PULLUP);
    etat_ab[i] = (digitalRead(encodeurs[i].a) << 1) | digitalRead(encodeurs[i].b);
  }
  afficher();
  annoncer();
}

void loop() {
  unsigned long maintenant = millis();

  // messages de Pepit
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { lire_message(); longueur = 0; }
    else if (c != '\r' && longueur < sizeof(ligne) - 1) ligne[longueur++] = c;
  }
  // pas encore de réponse, ou plus rien depuis longtemps (Pepit relancé) : s'annoncer
  if ((!recu && maintenant - derniere_annonce > 2000) ||
      (recu && maintenant - derniere_reception > 15000 && maintenant - derniere_annonce > 15000)) {
    annoncer();
  }

  // encodeurs et poussoirs
  for (uint8_t i = 0; i < 3; i++) {
    Encodeur &e = encodeurs[i];
    uint8_t ab = (digitalRead(e.a) << 1) | digitalRead(e.b);
    if (ab != etat_ab[i]) {
      quarts[i] += QUADRATURE[(etat_ab[i] << 2) | ab];
      etat_ab[i] = ab;
      if (quarts[i] >= TRANSITIONS_PAR_CRAN) { crans[i] += INVERSER_SENS ? -1 : 1; quarts[i] = 0; }
      if (quarts[i] <= -TRANSITIONS_PAR_CRAN) { crans[i] += INVERSER_SENS ? 1 : -1; quarts[i] = 0; }
    }
    bool bas = digitalRead(e.sw) == LOW;            // poussoir vers la masse
    if (bas != appuye[i] && maintenant - changement_bouton[i] > 30) {   // anti-rebond
      appuye[i] = bas;
      changement_bouton[i] = maintenant;
      envoyer(e.var_poussoir, bas ? 1 : 0);
    }
  }
  // les crans partent groupés, toutes les 30 ms
  if (maintenant - dernier_envoi > 30) {
    dernier_envoi = maintenant;
    for (uint8_t i = 0; i < 3; i++) {
      if (crans[i]) { envoyer(encodeurs[i].var_crans, crans[i]); crans[i] = 0; }
    }
  }

  if (affichage_a_refaire) afficher();
}
