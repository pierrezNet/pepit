// Petit écran générique Pepit : ESP32 + écran couleur, en wifi.
//
// Pepit dessine l'instrument et envoie l'image ; la carte ne fait que l'afficher. Elle ne
// sait pas ce qu'elle montre : changer de cadran, c'est changer le profil dans Pepit, sans
// reprogrammer la carte.
//
// Avant de compiler : copier secrets.h.example en secrets.h (wifi, adresse du PC). Un autre
// modèle d'écran : un pilote de plus (voir ecran_st7687s.h) et un environnement dans
// platformio.ini.
//
// Protocole (décrit aussi dans pepit/hw/ecran_reseau.py) : la carte se connecte à Pepit et
// se présente d'une ligne,
//   PEPIT-ECRAN version=1 ecran=st7687s largeur=128 hauteur=128 rond=1
// puis reçoit des messages, en-tête de 17 octets petit-boutiste et données :
//   « PEPI », type (1), x, y, largeur, hauteur (2 chacun), taille des données (4)
//   type 1 : une zone, en RGB565 petit-boutiste, ligne par ligne
//   type 2 : fin de l'image (x : son numéro) ; la carte l'affiche et répond « OK <numéro> »
// Pepit envoie au moins une fin d'image toutes les 2 s : silence = liaison perdue.

#include <Arduino.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#if __has_include("secrets.h")
#include "secrets.h"
#else
#warning "secrets.h absent : programme compile sans wifi (copier secrets.h.example)"
#include "secrets.h.example"
#endif
#ifndef PEPIT_HOTE
#define PEPIT_HOTE "192.168.1.20"
#endif
#ifndef PEPIT_PORT
#define PEPIT_PORT 8094
#endif
#ifndef NOM_CARTE
#define NOM_CARTE "pepit-ecran"
#endif

#if defined(ECRAN_ST7687S)
#include "ecran_st7687s.h"
#else
#error "aucun ecran choisi : voir build_flags dans platformio.ini"
#endif
#include "police.h"

const uint32_t SILENCE = 10000;         // ms sans rien recevoir : on se reconnecte
const uint32_t ATTENTE_ZONE = 3000;     // ms au plus pour recevoir un message commencé
const uint32_t REPRISE = 2000;          // ms entre deux essais de connexion

const uint8_t ZONE = 1, FIN = 2;
struct __attribute__((packed)) Entete {
  char magie[4];
  uint8_t type;
  uint16_t x, y, l, h;
  uint32_t taille;
};
static_assert(sizeof(Entete) == 17, "en-tete de 17 octets");

uint16_t fb[W * H];                     // l'image, RGB565
bool changee[H];                        // lignes à renvoyer à l'écran
WiFiClient client;
uint32_t dernier = 0;                   // instant du dernier message reçu

// Messages ************************************************************************
void texte(const char* s, int y, int zoom) {
  int x0 = (W - ((int)strlen(s) * 6 - 1) * zoom) / 2;
  for (; *s; s++, x0 += 6 * zoom) {
    const uint8_t* g = glyphe(toupper(*s));   // la police n'a que des majuscules
    for (int j = 0; j < 7 * zoom; j++)
      for (int i = 0; i < 5 * zoom; i++) {
        int x = x0 + i, yy = y + j;
        if (((g[j / zoom] >> (4 - i / zoom)) & 1) && x >= 0 && x < W && yy >= 0 && yy < H)
          fb[yy * W + x] = 0xAD55;      // gris clair
      }
  }
}

void message(const char* titre, const char* detail1 = "", const char* detail2 = "") {
  memset(fb, 0, sizeof(fb));
  texte(titre, H / 2 - 18, 2);
  texte(detail1, H / 2 + 8, 1);
  texte(detail2, H / 2 + 22, 1);
  envoyerLignes(fb, 0, H - 1);
}

void messageAttente() {                 // l'adresse de la carte sert à la reprogrammer
  char pc[48];
  snprintf(pc, sizeof(pc), "%s:%d", PEPIT_HOTE, PEPIT_PORT);
  message("ATTENTE", pc, WiFi.localIP().toString().c_str());
}

// Réception ***********************************************************************
bool lire(void* ou, size_t n) {         // exactement n octets, ou faux
  uint8_t* p = (uint8_t*)ou;
  uint32_t t0 = millis();
  while (n) {
    int k = client.read(p, n);
    if (k > 0) {
      p += k;
      n -= k;
    } else {
      if (!client.connected() || millis() - t0 > ATTENTE_ZONE) return false;
      delay(1);
    }
  }
  return true;
}

void afficher() {                       // seulement les lignes changées, par groupes
  for (int y = 0; y < H; y++) {
    if (!changee[y]) continue;
    int y0 = y;
    while (y < H && changee[y]) changee[y++] = false;
    envoyerLignes(fb, y0, y - 1);
  }
}

// Un message de Pepit ; faux s'il est incompréhensible (on coupe et on recommence)
bool recevoir() {
  Entete e;
  if (!lire(&e, sizeof(e)) || memcmp(e.magie, "PEPI", 4)) return false;
  if (e.type == FIN) {
    if (e.taille) return false;
    afficher();
    client.printf("OK %u\n", e.x);
    return true;
  }
  if (e.type != ZONE || !e.l || !e.h || e.x + e.l > W || e.y + e.h > H ||
      e.taille != 2UL * e.l * e.h)
    return false;
  for (int y = e.y; y < e.y + e.h; y++) {
    if (!lire(fb + y * W + e.x, 2 * e.l)) return false;
    changee[y] = true;
  }
  return true;
}

void couper() {
  client.stop();
  memset(changee, 0, sizeof(changee));
  if (WiFi.status() == WL_CONNECTED) messageAttente();
}

// Programme ***********************************************************************
void setup() {
  Serial.begin(115200);
  ecranInit();
  message("WIFI", NOM_CARTE);
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(NOM_CARTE);
  WiFi.setSleep(false);                 // images sans à-coups
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  if (WiFi.waitForConnectResult(20000) != WL_CONNECTED) {
    Serial.println("wifi : échec, nouvel essai");
    delay(3000);
    ESP.restart();
  }
  Serial.printf("wifi : %s\n", WiFi.localIP().toString().c_str());
  ArduinoOTA.setHostname(NOM_CARTE);
  ArduinoOTA.onStart([]() {
    client.stop();
    message("MAJ", NOM_CARTE);
  });
  ArduinoOTA.begin();
  messageAttente();
}

void loop() {
  static uint32_t essai = 0, wifi = 0;
  static bool relie = false;
  ArduinoOTA.handle();

  if (WiFi.status() != WL_CONNECTED) {  // l'ESP32 se reconnecte seul ; sinon on redémarre
    if (relie) message("WIFI", NOM_CARTE);
    relie = false;
    client.stop();
    if (!wifi) wifi = millis();
    if (millis() - wifi > 30000) ESP.restart();
    delay(100);
    return;
  }
  if (wifi) {                           // wifi revenu
    wifi = 0;
    messageAttente();
  }

  if (!client.connected()) {
    if (relie) {                        // Pepit arrêté : pas d'image figée trompeuse
      relie = false;
      couper();
    }
    if (essai && millis() - essai < REPRISE) {
      delay(10);
      return;
    }
    if (client.connect(PEPIT_HOTE, PEPIT_PORT, 1000)) {
      client.setNoDelay(true);
      client.printf("PEPIT-ECRAN version=1 ecran=%s largeur=%d hauteur=%d rond=%d\n",
                    ECRAN_NOM, W, H, ECRAN_ROND);
      dernier = millis();
      relie = true;
    }
    essai = millis();
    return;
  }
  if (client.available()) {
    if (recevoir()) {
      dernier = millis();
    } else {
      Serial.println("message incompris ou incomplet : reconnexion");
      relie = false;
      couper();
    }
  } else if (millis() - dernier > SILENCE) {
    Serial.println("Pepit ne répond plus : reconnexion");
    relie = false;
    couper();
  } else {
    delay(1);
  }
}
